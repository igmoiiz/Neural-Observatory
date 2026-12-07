"""FastAPI application factory and local entry point."""

from fastapi import APIRouter, FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from event_schema import EVENT_SCHEMA_VERSION
from no_ir import SCHEMA_VERSION
from observatory_api.db import create_db_engine, make_sessionmaker, upgrade_database
from observatory_api.errors import RequestIdMiddleware, install_error_handlers
from observatory_api.routes import graphs, projects
from observatory_api.settings import LOOPBACK_HOST, Settings

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. The database must already be migrated (see :func:`main`)."""
    settings = settings or Settings.from_env()
    app = FastAPI(title="Neural Observatory API", version="0.1.0")
    engine = create_db_engine(settings.database_url)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)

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
    app.include_router(api)
    return app


def main() -> None:
    import uvicorn

    settings = Settings.from_env()
    upgrade_database(settings.database_url)
    uvicorn.run(create_app(settings), host=LOOPBACK_HOST, port=settings.port)


if __name__ == "__main__":
    main()
