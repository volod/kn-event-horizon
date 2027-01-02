"""The creates that apply started and what InvenTree refused, beside the exchange journal.

A create is recorded, and synced, before it is sent. When apply starts again and the object has no
binding, the record says that the create may have landed: the object is looked up by its natural
key instead of being created a second time. The exchange ledger stays the authority for bindings;
this file only tells a create that was never sent from one whose answer was lost.

A create that InvenTree refused made no object, so its record is closed. A refused field write is
recorded by the key of its ledger operation: that operation stays closed, and apply may send the value
again as a new one.
"""

import json
import os
from collections.abc import Iterator
from pathlib import Path

CREATES_NAME = "creates-v1.jsonl"
_MODE = 0o600


class CreateLog:
    """Started and refused creates by resource, KN ID and series, and refused writes, one JSON line
    each. The last line of a create counts."""

    def __init__(self, directory: Path) -> None:
        self.path = directory / CREATES_NAME

    def started(self, resource: str, kn_id: str, series: str) -> bool:
        begun, refused = _line(resource, kn_id, series), _line(resource, kn_id, series, True)
        found = [line for line in self._lines() if line in (begun, refused)]
        return bool(found) and found[-1] == begun

    def keys(self) -> frozenset[tuple[str, str, str]]:
        """Every started create that was not refused, as resource, KN ID and series.

        A line that a stop cut off names no create: it is synced before the create is sent."""
        open_creates: dict[tuple[str, str, str], bool] = {}
        for line in self._lines():
            if (found := _create(line)) is not None:
                open_creates[found[0]] = found[1]
        return frozenset(key for key, begun in open_creates.items() if begun)

    def begin(self, resource: str, kn_id: str, series: str) -> None:
        self._append(_line(resource, kn_id, series))

    def refuse(self, resource: str, kn_id: str, series: str) -> None:
        """Close a started create: InvenTree answered that it makes no object."""
        self._append(_line(resource, kn_id, series, True))

    def refused_write(self, operation: str) -> bool:
        return _write_line(operation) in self._lines()

    def refuse_write(self, operation: str) -> None:
        """Record that InvenTree refused the field write of this ledger operation."""
        self._append(_write_line(operation))

    def _lines(self) -> Iterator[str]:
        if not self.path.is_file():
            return
        with self.path.open("r", encoding="ascii") as stream:
            for line in stream:
                yield line.rstrip("\n")

    def _append(self, line: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
        descriptor = os.open(self.path, flags, _MODE)
        try:
            size = os.fstat(descriptor).st_size
            # A stop can cut a line off. The next one must not be joined to it.
            start = "\n" if size and os.pread(descriptor, 1, size - 1) != b"\n" else ""
            os.write(descriptor, f"{start}{line}\n".encode("ascii"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _create(line: str) -> tuple[tuple[str, str, str], bool] | None:
    """The create that a line names, and whether it was started and not refused."""
    try:
        row = json.loads(line)
        return (row["resource"], row["kn_id"], row["series"]), "refused" not in row
    except (ValueError, KeyError, TypeError):
        return None


def _line(resource: str, kn_id: str, series: str, refused: bool = False) -> str:
    body: dict[str, object] = {"kn_id": kn_id, "resource": resource, "series": series}
    return _text({**body, "refused": True} if refused else body)


def _write_line(operation: str) -> str:
    return _text({"operation": operation, "refused": True})


def _text(body: dict[str, object]) -> str:
    return json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
