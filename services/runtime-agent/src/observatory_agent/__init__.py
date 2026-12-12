"""Runtime agent. Launched by file path inside the target interpreter; see agent.py."""

from pathlib import Path

AGENT_SCRIPT = Path(__file__).with_name("agent.py")
