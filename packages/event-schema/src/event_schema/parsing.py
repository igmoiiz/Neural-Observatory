"""Bounded parsing of untrusted event messages (Security.md §13)."""

from event_schema.models import EVENT_ADAPTER, Event

DEFAULT_MAX_EVENT_BYTES = 64 * 1024


class EventTooLargeError(ValueError):
    """Raised when a raw message exceeds the configured size limit."""


def parse_event(raw: str | bytes, max_bytes: int = DEFAULT_MAX_EVENT_BYTES) -> Event:
    """Validate a JSON event, rejecting oversized input before parsing it."""
    size = len(raw.encode("utf-8")) if isinstance(raw, str) else len(raw)
    if size > max_bytes:
        raise EventTooLargeError(f"event is {size} bytes; limit is {max_bytes}")
    return EVENT_ADAPTER.validate_json(raw)
