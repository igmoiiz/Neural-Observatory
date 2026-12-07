"""Consumer-side sequence tracking: duplicate drop, gap detection, resume point.

Producers number events per run from 0 with no gaps. A consumer feeds every
received event's ``(run_id, sequence)`` to :class:`SequenceTracker`, which says
whether it is new or a duplicate, which sequences are still missing, and where
to resume after a reconnect.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class Delivery(StrEnum):
    NEW = "new"
    DUPLICATE = "duplicate"


@dataclass
class _RunState:
    contiguous: int = -1
    """Highest sequence such that every sequence <= it has been received."""
    ahead: set[int] = field(default_factory=set)
    """Received sequences above ``contiguous + 1``."""


class SequenceTracker:
    def __init__(self) -> None:
        self._runs: dict[UUID, _RunState] = {}

    def observe(self, run_id: UUID, sequence: int) -> Delivery:
        if sequence < 0:
            raise ValueError("sequence must be >= 0")
        state = self._runs.setdefault(run_id, _RunState())
        if sequence <= state.contiguous or sequence in state.ahead:
            return Delivery.DUPLICATE
        state.ahead.add(sequence)
        while state.contiguous + 1 in state.ahead:
            state.contiguous += 1
            state.ahead.remove(state.contiguous)
        return Delivery.NEW

    def resume_after(self, run_id: UUID) -> int:
        """Last contiguous sequence received; ask the server to replay after it (-1 = all)."""
        state = self._runs.get(run_id)
        return -1 if state is None else state.contiguous

    def missing(self, run_id: UUID) -> list[int]:
        """Sequences below the highest received one that have not arrived."""
        state = self._runs.get(run_id)
        if state is None or not state.ahead:
            return []
        received = state.ahead
        return [s for s in range(state.contiguous + 1, max(received)) if s not in received]
