"""FastAPI application factory and local entry point."""

from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from adapter_pytorch import PyTorchAdapter
from adapter_sdk import FrameworkAdapter
from event_schema import EVENT_SCHEMA_VERSION
from no_ir import SCHEMA_VERSION
from observatory_api.db import create_db_engine, make_sessionmaker, upgrade_database
from observatory_api.errors import (
    OriginGuardMiddleware,
    RequestIdMiddleware,
    install_error_handlers,
)
from observatory_api.jobs import ScanRunner
from observatory_api.routes import graphs, projects, runtime, scans
from observatory_api.runtime.capabilities import IsolationCapabilities, probe_capabilities
from observatory_api.runtime.captures import pytorch_capture_handler
from observatory_api.runtime.supervisor import RunSupervisor
from observatory_api.settings import LOOPBACK_HOST, Settings

API_PREFIX = "/api/v1"


def default_adapters() -> Sequence[FrameworkAdapter]:
    return [PyTorchAdapter()]


def create_app(
    settings: Settings | None = None,
    adapters_factory: Callable[[], Sequence[FrameworkAdapter]] = default_adapters,
    capabilities: Callable[[], IsolationCapabilities] = probe_capabilities,
) -> FastAPI:
    """Build the app. The database must already be migrated (see :func:`main`)."""
    settings = settings or Settings.from_env()
    engine = create_db_engine(settings.database_url)
    factory = make_sessionmaker(engine)
    runner = ScanRunner(factory, adapters_factory)
    supervisor = RunSupervisor(factory, capabilities, pytorch_capture_handler)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        runner.recover_interrupted()
        supervisor.recover_interrupted()
        yield
        supervisor.shutdown()
        runner.shutdown()

    app = FastAPI(title="Neural Observatory API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = factory
    app.state.scan_runner = runner
    app.state.run_supervisor = supervisor
    app.state.capabilities = capabilities

    app.add_middleware(OriginGuardMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))
    app.add_middleware(RequestIdMiddleware)
    install_error_handlers(app)

    api = APIRouter(prefix=API_PREFIX)

    @api.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "no_ir_schema_version": SCHEMA_VERSION,
            "event_schema_version": EVENT_SCHEMA_VERSION,
        }

    api.include_router(projects.router)
    api.include_router(graphs.router)
    api.include_router(scans.router)
    api.include_router(runtime.router)
    app.include_router(api)
    return app


def main() -> None:
    import uvicorn

    settings = Settings.from_env()
    upgrade_database(settings.database_url)
    uvicorn.run(create_app(settings), host=LOOPBACK_HOST, port=settings.port)


if __name__ == "__main__":
    main()
