"""Small standard-library telemetry helpers for agent-foundry."""

from __future__ import annotations

import datetime as dt
import json
import logging
import uuid
from pathlib import Path
from typing import Any


def new_trace_id() -> str:
    """Return a unique, opaque identifier for one planning or execution trace."""
    return uuid.uuid4().hex


def get_logger(name: str) -> logging.Logger:
    """Return a named logger without changing global logging configuration."""
    return logging.getLogger(name)


def record_audit_event(
    audit_log_path: Path | None,
    trace_id: str,
    event: str,
    **fields: Any,
) -> dict[str, Any]:
    """Append one JSONL event when a path is supplied, and always return its record."""
    record: dict[str, Any] = {
        **fields,
        "timestamp": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
        "trace_id": trace_id,
        "event": event,
    }
    if audit_log_path is not None:
        try:
            path = Path(audit_log_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        except (OSError, TypeError, ValueError):
            # Telemetry must never interrupt planning or execution.
            pass
    return record
