"""API settings. The server binds to loopback only; this is not configurable."""

import os
from dataclasses import dataclass, field
from pathlib import Path

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
ENV_DATABASE_URL = "NEURAL_OBSERVATORY_DATABASE_URL"
ENV_PORT = "NEURAL_OBSERVATORY_PORT"


def default_database_url() -> str:
    data_dir = Path.home() / ".neural-observatory"
    return f"sqlite:///{(data_dir / 'observatory.db').as_posix()}"


def default_environments_dir() -> str:
    return str(Path.home() / ".neural-observatory" / "envs")


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=default_database_url)
    port: int = DEFAULT_PORT
    environments_dir: str = field(default_factory=default_environments_dir)
    """Virtual environments kept outside projects; offered as interpreter candidates."""
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    """Accepted ``Host`` headers; guards the loopback API against DNS rebinding."""
    allowed_origins: tuple[str, ...] = (
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    )
    """Browser origins allowed to send state-changing requests (the local web UI)."""

    @classmethod
    def from_env(cls) -> "Settings":
        port_text = os.environ.get(ENV_PORT)
        port = DEFAULT_PORT if port_text is None else int(port_text)
        if not 1 <= port <= 65535:
            raise ValueError(f"{ENV_PORT} must be 1-65535, got {port}")
        return cls(
            database_url=os.environ.get(ENV_DATABASE_URL) or default_database_url(), port=port
        )
