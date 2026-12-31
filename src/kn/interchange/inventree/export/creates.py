"""The creates that apply started, beside the exchange journal of the instance.

A create is recorded, and synced, before it is sent. When apply starts again and the object has no
binding, the record says that the create may have landed: the object is looked up by its natural
key instead of being created a second time. The exchange ledger stays the authority for bindings;
this file only tells a create that was never sent from one whose answer was lost.
"""

import json
import os
from pathlib import Path

CREATES_NAME = "creates-v1.jsonl"
_MODE = 0o600


class CreateLog:
    """Started creates, one JSON line each, keyed by resource, KN ID and series."""

    def __init__(self, directory: Path) -> None:
        self.path = directory / CREATES_NAME

    def started(self, resource: str, kn_id: str, series: str) -> bool:
        if not self.path.is_file():
            return False
        wanted = _line(resource, kn_id, series)
        with self.path.open("r", encoding="ascii") as stream:
            return any(line.rstrip("\n") == wanted for line in stream)

    def keys(self) -> frozenset[tuple[str, str, str]]:
        """Every started create, as resource, KN ID and series.

        A line that a stop cut off names no create: it is synced before the create is sent."""
        if not self.path.is_file():
            return frozenset()
        with self.path.open("r", encoding="ascii") as stream:
            return frozenset(key for line in stream if (key := _key(line)) is not None)

    def begin(self, resource: str, kn_id: str, series: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
        descriptor = os.open(self.path, flags, _MODE)
        try:
            size = os.fstat(descriptor).st_size
            # A stop can cut a line off. The next one must not be joined to it.
            start = "\n" if size and os.pread(descriptor, 1, size - 1) != b"\n" else ""
            os.write(descriptor, f"{start}{_line(resource, kn_id, series)}\n".encode("ascii"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _key(line: str) -> tuple[str, str, str] | None:
    try:
        row = json.loads(line)
        return (row["resource"], row["kn_id"], row["series"])
    except (ValueError, KeyError, TypeError):
        return None


def _line(resource: str, kn_id: str, series: str) -> str:
    body = {"kn_id": kn_id, "resource": resource, "series": series}
    return json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
