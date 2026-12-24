"""The stderr stream of a `kn` command: operator lines and structured English diagnostics.

Command results and errors use the `kn.operator` logger and print as their own text: one line or
block for a human, one JSON document with `--json`. Every other record is a diagnostic and prints
as one ASCII JSON object per line. `LOG_LEVEL` sets the level of the `kn` loggers only, so a chosen
`INFO` or `DEBUG` never enables SQL, HTTP or other third-party records. Unset, no diagnostic
prints: a human run shows only operator lines and a `--json` run writes one JSON document.
"""

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime

OPERATOR_LOGGER = "kn.operator"
DOMAIN_LOGGER = "kn"
LEVEL_VARIABLE = "LOG_LEVEL"
# The standard names and the `WARN` and `FATAL` aliases that Python's logging also accepts.
LEVEL_NAMES = ("DEBUG", "INFO", "WARNING", "WARN", "ERROR", "CRITICAL", "FATAL")
# Above every standard level: no diagnostic record reaches the stream.
SILENT_LEVEL = logging.CRITICAL + 1
_TIME_PRECISION = "milliseconds"


class LogLevelError(ValueError):
    """`LOG_LEVEL` names no standard level."""


def diagnostic_level(environ: Mapping[str, str]) -> int:
    """Return the chosen diagnostic level; unset or blank is silent."""
    name = environ.get(LEVEL_VARIABLE, "").strip().upper()
    if not name:
        return SILENT_LEVEL
    if name not in LEVEL_NAMES:
        raise LogLevelError(LEVEL_VARIABLE)
    return logging.getLevelNamesMapping()[name]


class StreamFormatter(logging.Formatter):
    """Operator records keep their text; diagnostics become one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        if record.name == OPERATOR_LOGGER:
            return record.getMessage()
        created = datetime.fromtimestamp(record.created, UTC)
        entry = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "time": created.isoformat(timespec=_TIME_PRECISION),
        }
        # The exception type only: exception text can carry connection strings or source data.
        if record.exc_info is not None and record.exc_info[0] is not None:
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=True, sort_keys=True)


class _StreamFilter(logging.Filter):
    def __init__(self, level: int) -> None:
        super().__init__()
        self.level = level

    def filter(self, record: logging.LogRecord) -> bool:
        return record.name == OPERATOR_LOGGER or record.levelno >= self.level


@contextmanager
def operator_stream(level: int) -> Iterator[None]:
    """Route one command's records to stderr and restore the logging state afterwards."""
    root = logging.getLogger()
    operator = logging.getLogger(OPERATOR_LOGGER)
    domain = logging.getLogger(DOMAIN_LOGGER)
    saved = operator.level, domain.level
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(StreamFormatter())
    handler.addFilter(_StreamFilter(level))
    operator.setLevel(logging.INFO)
    domain.setLevel(level)
    root.addHandler(handler)
    try:
        yield
    finally:
        root.removeHandler(handler)
        operator.setLevel(saved[0])
        domain.setLevel(saved[1])
