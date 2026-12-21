"""Shared helpers for building ClickHouse parameterized queries.

These are cross-module utilities — both `services/trace_reader.py` and
`routers/internal/detectors.py` rely on them, so the helpers live in a feature-neutral
spot rather than as private symbols inside any one caller.
"""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException


def to_utc_naive(dt: datetime) -> datetime:
    """Normalize an offset or naive UTC timestamp for window arithmetic."""
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def bind_read_window(params: dict) -> dict:
    """Bind [start_after, end_before) after building filters using the original keys."""
    # clickhouse-connect strips the _64 suffix and sends fractional seconds.
    # A naive datetime would be interpreted in the API server's local zone.
    bound = params.copy()
    for key in ("start_after", "end_before"):
        if key not in bound:
            continue
        try:
            stamp = to_utc_naive(bound.pop(key)).replace(tzinfo=UTC)
            # Both >= and < need the first stored millisecond at or after the bound.
            bound[key + "_64"] = stamp + timedelta(microseconds=-stamp.microsecond % 1000)
        except OverflowError as exc:
            raise HTTPException(status_code=422, detail=f"{key} is out of range") from exc
    return bound


def escape_ilike(value: str) -> str:
    """Escape ClickHouse ILIKE wildcards (`%`, `_`) plus the escape char itself.

    ClickHouse ILIKE treats `%` and `_` as wildcards and uses backslash as the
    default escape character. Wrapping user input through this function makes
    those characters match literally instead — e.g. searching for "100%" hits
    rows literally containing "100%", not every row containing "100".
    """
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
