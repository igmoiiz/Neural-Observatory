"""Find candidate project interpreters WITHOUT launching them.

Launching an interpreter runs its site initialisation, which is execution, so
discovery only reads ``pyvenv.cfg`` as text.
"""

import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

VENV_DIRS = (".venv", "venv", "env", ".env-venv")
MAX_CFG_BYTES = 16 * 1024


class InterpreterCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    path: str
    venv_dir: str
    version: str | None
    """From pyvenv.cfg; not verified by running the interpreter."""
    home: str | None


def _read_cfg(cfg: Path) -> dict[str, str]:
    if cfg.is_symlink() or not cfg.is_file() or cfg.stat().st_size > MAX_CFG_BYTES:
        return {}
    values = {}
    for line in cfg.read_text("utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip().lower()] = value.strip()
    return values


def find_interpreters(project_root: str) -> list[InterpreterCandidate]:
    root = Path(project_root)
    exe = Path("Scripts", "python.exe") if sys.platform == "win32" else Path("bin", "python")
    found = []
    for name in VENV_DIRS:
        venv = root / name
        cfg = _read_cfg(venv / "pyvenv.cfg")
        candidate = venv / exe
        if cfg and candidate.exists():
            found.append(
                InterpreterCandidate(
                    path=str(candidate),
                    venv_dir=name,
                    version=cfg.get("version") or cfg.get("version_info"),
                    home=cfg.get("home"),
                )
            )
    return found
