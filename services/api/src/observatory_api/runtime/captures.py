"""Hand a run's raw capture to the framework adapter and label the resulting graph."""

from datetime import UTC, datetime

from pydantic import ValidationError

from adapter_pytorch.normalize import CaptureFailedError, normalize_capture
from no_ir import ArchitectureGraph
from observatory_api.runtime.config import ExecutionConfig
from observatory_api.runtime.supervisor import CaptureRejectedError


def pytorch_capture_handler(config: ExecutionConfig, run_id: str, raw: bytes) -> ArchitectureGraph:
    recipe = config.recipe
    if recipe is None:
        raise CaptureRejectedError("capture_unexpected", "this run was not an inspection")
    try:
        return normalize_capture(
            raw,
            project_id=config.project_id,
            model_id=recipe.model_id(),
            graph_id=f"run:{run_id}",
            captured_at=datetime.now(UTC),
            metadata={
                "run_id": run_id,
                "class": f"{recipe.source_path}:{recipe.class_name}",
                "constructor_arguments": recipe.arguments,
                "example_inputs": [i.model_dump(mode="json") for i in recipe.inputs],
                "config_sources": [c.model_dump(mode="json") for c in recipe.config_sources],
            },
        )
    except CaptureFailedError as exc:
        raise CaptureRejectedError(exc.code, exc.message) from exc
    except (ValidationError, RecursionError) as exc:
        raise CaptureRejectedError(
            "capture_invalid", f"the capture failed validation ({type(exc).__name__})"
        ) from exc
