"""Append-only exchange journal under `$DATA_DIR/exchange/<counterpart>/`."""

import fcntl
import logging
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from kn.interchange.ledger.checks import counterpart
from kn.interchange.ledger.model import FieldSync
from kn.interchange.ledger.refs import SyncKey, sync_key
from kn.interchange.sync.codec import decode, encode
from kn.interchange.sync.model import EXCHANGE, JOURNAL_NAME
from kn.keys.forms import KeyFormError
from kn.review.journal import _sync_directory

logger = logging.getLogger(__name__)

_INCOMPLETE = "incomplete exchange ledger; restore before appending"
_INVALID = "invalid exchange ledger; restore before appending"
_SYMLINK = "exchange ledger path must not contain symlinks"
Event = tuple[str, object]


class Journal:
    """One counterpart's ledger. A repeated canonical line is not written again.

    A sync row is the state of a field, and a field can return to an earlier state. So its line is
    left out only while it is the last one of that field.
    """

    def __init__(self, data_dir: Path, counterpart_id: str) -> None:
        if counterpart(counterpart_id, ("counterpart_id",)):
            raise ValueError("use a synthetic counterpart id")
        self.data_dir = data_dir
        self.counterpart_id = counterpart_id
        self.path = data_dir / EXCHANGE / counterpart_id / JOURNAL_NAME

    def read(self) -> tuple[Event, ...]:
        """The durable events. A missing file is an empty ledger and is not created."""
        self._check_path()
        if not self.path.exists():
            return ()
        with self.locked() as locked:
            return locked.events

    def append(self, records: Sequence[Event]) -> int:
        """Append unknown lines and fsync them. Return how many were new."""
        self._check_path()
        if not records:
            return 0
        with self.locked() as locked:
            added = locked.append(records)
        if added:
            logger.info(
                "appended exchange ledger counterpart=%s events=%s",
                self.counterpart_id,
                added,
            )
        return added

    @contextmanager
    def locked(self) -> Iterator["LockedJournal"]:
        """One exclusive lock covers validation and the durable append."""
        self._check_path()
        directory = self.path.parent
        directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "r+b") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            _sync_directory(directory)
            _sync_directory(directory.parent)
            yield LockedJournal(stream)

    def _check_path(self) -> None:
        if any(part.is_symlink() for part in (self.path, *self.path.parents)):
            raise ValueError(_SYMLINK)


class LockedJournal:
    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        content = stream.read()
        if content and not content.endswith(b"\n"):
            raise ValueError(_INCOMPLETE)
        self.events = _events(content)
        self._lines = {encode(kind, body) for kind, body in self.events}
        self._states = _states(self.events)

    def append(self, records: Sequence[Event]) -> int:
        fresh = [record for record in records if not self._known(record)]
        if not fresh:
            return 0
        lines = [encode(kind, body) for kind, body in fresh]
        for line in lines:
            decode(line)  # A line that no reader accepts would make the whole ledger unreadable.
        encoded = "".join(line + "\n" for line in lines).encode("ascii")
        self.stream.seek(0, os.SEEK_END)
        self.stream.write(encoded)
        self.stream.flush()
        os.fsync(self.stream.fileno())
        self.events = (*self.events, *fresh)
        self._lines.update(lines)
        self._states.update(_states(fresh))
        return len(fresh)

    def _known(self, record: Event) -> bool:
        body = record[1]
        if isinstance(body, FieldSync):
            return self._states.get(sync_key(body)) == body
        return encode(*record) in self._lines


def _states(events: Sequence[Event]) -> dict[SyncKey, FieldSync]:
    """The last sync row of each field."""
    return {sync_key(body): body for _, body in events if isinstance(body, FieldSync)}


def exchange_journals(data_dir: Path) -> tuple[Journal, ...]:
    """Every counterpart ledger under `data_dir`. A missing directory is empty."""
    root = data_dir / EXCHANGE
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise ValueError(_SYMLINK)
    found = []
    for child in sorted(root.iterdir()):
        journal = _child(data_dir, child)
        if journal is not None:
            found.append(journal)
    return tuple(found)


def _child(data_dir: Path, child: Path) -> Journal | None:
    """A counterpart journal, or None for plans, reports and other exchange artifacts."""
    if child.is_symlink():
        raise ValueError(_SYMLINK)
    if not child.is_dir():
        return None
    ledger = child / JOURNAL_NAME
    if counterpart(child.name, ("counterpart_id",)):
        if ledger.exists():
            raise ValueError("exchange ledger counterpart directory is invalid")
        return None
    if not ledger.exists():
        return None
    return Journal(data_dir, child.name)


def _events(content: bytes) -> tuple[Event, ...]:
    if not content:
        return ()
    try:
        text = content.decode("ascii")
    except UnicodeError:
        raise ValueError(_INVALID) from None
    lines = text.splitlines()
    if any(not line for line in lines):
        raise ValueError(_INVALID)
    try:
        return tuple(decode(line) for line in lines)
    except KeyFormError:
        raise
    except (KeyError, TypeError, ValueError):
        raise ValueError(_INVALID) from None
