"""In-process background scan jobs (no task queue; delivery-plan efficiency rule 5).

One worker thread runs scans serially. Scanning only reads files; it never
executes project code (Security.md §4).
"""

import logging
import zlib
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from adapter_sdk import FrameworkAdapter
from observatory_api.orm import AnalysisJob, Project, ScanReportRecord
from observatory_scanner import DiscoveryReport, ScanLimits, analyze_project

log = logging.getLogger("observatory_api.jobs")


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


ACTIVE = (JobStatus.QUEUED.value, JobStatus.RUNNING.value)
SCAN = "scan"


def _now() -> datetime:
    return datetime.now(UTC)


class ScanRunner:
    def __init__(
        self,
        factory: sessionmaker[Session],
        adapters_factory: Callable[[], Sequence[FrameworkAdapter]],
        limits: ScanLimits | None = None,
    ) -> None:
        self._factory = factory
        self._adapters_factory = adapters_factory
        self._limits = limits or ScanLimits()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scan")

    def recover_interrupted(self) -> int:
        """Mark jobs left active by a previous process as failed."""
        with self._factory() as session:
            result = session.execute(
                update(AnalysisJob)
                .where(AnalysisJob.status.in_(ACTIVE))
                .values(
                    status=JobStatus.FAILED.value,
                    finished_at=_now(),
                    error_code="interrupted",
                    error_message="the server stopped before the job finished",
                )
            )
            session.commit()
            return result.rowcount or 0

    def submit(self, session: Session, project: Project) -> tuple[AnalysisJob, bool]:
        """Queue a scan; returns (job, created). An active scan is reused, not duplicated."""
        existing = session.scalars(
            select(AnalysisJob)
            .where(
                AnalysisJob.project_id == project.id,
                AnalysisJob.kind == SCAN,
                AnalysisJob.status.in_(ACTIVE),
            )
            .limit(1)
        ).first()
        if existing is not None:
            return existing, False
        job = AnalysisJob(project_id=project.id, kind=SCAN, status=JobStatus.QUEUED.value)
        session.add(job)
        session.commit()
        self._executor.submit(self._run, job.id, project.root_path)
        return job, True

    def _run(self, job_id: str, root_path: str) -> None:
        with self._factory() as session:
            job = session.get(AnalysisJob, job_id)
            if job is None:
                return
            job.status, job.started_at = JobStatus.RUNNING.value, _now()
            session.commit()
            try:
                report = analyze_project(Path(root_path), self._adapters_factory(), self._limits)
                session.add(
                    ScanReportRecord(
                        job_id=job.id,
                        project_id=job.project_id,
                        report_schema_version=report.report_schema_version,
                        payload=zlib.compress(report.model_dump_json().encode("utf-8")),
                    )
                )
                job.status = JobStatus.SUCCEEDED.value
            except FileNotFoundError:
                job.status, job.error_code = JobStatus.FAILED.value, "root_missing"
                job.error_message = "the project root no longer exists"
            except Exception as exc:
                log.exception("scan job %s failed", job_id)
                job.status, job.error_code = JobStatus.FAILED.value, "scan_failed"
                job.error_message = f"{type(exc).__name__}"
            job.finished_at = _now()
            session.commit()

    def wait_idle(self, timeout: float = 30.0) -> None:
        """Block until queued work is done (tests and graceful shutdown)."""
        self._executor.submit(lambda: None).result(timeout=timeout)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


def latest_report(session: Session, project_id: str) -> DiscoveryReport | None:
    """Report of the project's most recent successful scan."""
    record = session.scalars(
        select(ScanReportRecord)
        .join(AnalysisJob, AnalysisJob.id == ScanReportRecord.job_id)
        .where(AnalysisJob.project_id == project_id, AnalysisJob.kind == SCAN)
        .order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc())
        .limit(1)
    ).first()
    return None if record is None else load_report(record)


def load_report(record: ScanReportRecord) -> DiscoveryReport:
    return DiscoveryReport.model_validate_json(zlib.decompress(record.payload))
