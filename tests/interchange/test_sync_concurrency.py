"""Two sessions that perform one write at the same time send it once and keep one receipt."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from threading import Thread

import pytest

from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.load import load
from kn.interchange.sync import calls
from kn.interchange.sync import session as sessions
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.model import Intent, Write
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import (
    BOUND,
    CLASS_ID,
    COUNTERPART,
    RECORDED,
    RESOURCE,
    claim,
    kn,
)

ROOT = Path(__file__).resolve().parents[2]
FIELD = "part.mpn"
# How long the first session leaves the second one to finish before it continues.
OVERLAP_SECONDS = 0.5
JOIN_SECONDS = 10


class Shared:
    """One counterpart that both sessions call. `values` is what each read returns in turn."""

    def __init__(self, values: tuple[str, ...] = ()) -> None:
        self.writes = 0
        self.value = ""
        self.values = list(values)

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writes += 1
        self.value = value

    def read(self, resource: str, key: str, field_id: str) -> str:
        return self.values.pop(0) if self.values else self.value


def _binding() -> Binding:
    return Binding(
        COUNTERPART,
        RESOURCE,
        CLASS_ID,
        "part:1001",
        kn("a1"),
        "1",
        BOUND,
        "active",
        "none",
        None,
        None,
        "permitted",
        claim("a1"),
    )


def _ready(tmp: Path) -> tuple[Session, Session, Write]:
    first = Session(tmp, COUNTERPART, load(ROOT), claim("sync"))
    binding = _binding()
    first.bind(binding)
    first.own(FieldOwner(COUNTERPART, RESOURCE, CLASS_ID, FIELD, "kn", "permitted"))
    second = Session(tmp, COUNTERPART, load(ROOT), claim("sync"))
    write = Write(
        binding, FIELD, "kn", snapshot("1", "old"), snapshot("2", "new"), RECORDED, "permitted"
    )
    return first, second, write


def test_a_write_another_session_already_began_is_not_sent_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second, write = _ready(tmp_path)
    counterpart = Shared()
    _interleave(monkeypatch, calls, "_begin", lambda: second.perform(counterpart, write))
    first.perform(counterpart, write)
    assert counterpart.writes == 1
    receipts = [body for kind, body in first.journal.read() if kind == "receipt"]
    assert len(receipts) == 1


def test_a_second_reader_keeps_the_first_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second, write = _ready(tmp_path)
    counterpart = Shared()
    first.perform(counterpart, write)
    intent = next(body for kind, body in first.journal.read() if isinstance(body, Intent))
    journal = Journal(tmp_path, COUNTERPART)
    lines = journal.path.read_bytes().splitlines(keepends=True)
    journal.path.write_bytes(b"".join(lines[:-2]))
    later = Shared(('"new"', '"other"'))
    _interleave(
        monkeypatch, calls, "receipt_row", lambda: calls.recover(journal, load(ROOT), later)
    )
    (receipt,) = second.recover(later)
    stored = [body for kind, body in journal.read() if kind == "receipt"]
    assert len(stored) == 1
    assert stored[0] == receipt
    assert receipt.counterpart.value != intent.intended.value


@pytest.mark.parametrize("kind", ["binding", "owner"])
def test_two_sessions_cannot_both_store_a_rival_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """The second session runs between the first one's check and its append."""
    first, second = (Session(tmp_path, COUNTERPART, load(ROOT), claim("s")) for _ in range(2))
    binding = _binding()
    owner = FieldOwner(COUNTERPART, RESOURCE, CLASS_ID, FIELD, "kn", "permitted")
    if kind == "binding":
        mine, rival = binding, replace(binding, counterpart_key="part:1002")
        record, other, check = first.bind, second.bind, "_blocked"
    else:
        mine, rival = owner, replace(owner, owner="counterpart")
        record, other, check = first.own, second.own, "_owner"
    refused: list[str] = []

    def rival_call() -> None:
        try:
            other(rival)
        except LedgerError as error:
            refused.append(error.rule)

    thread = Thread(target=rival_call)

    def overlap() -> None:
        thread.start()
        thread.join(OVERLAP_SECONDS)

    _interleave(monkeypatch, sessions, check, overlap, after=True)
    record(mine)
    thread.join(JOIN_SECONDS)
    assert [body for _kind, body in first.journal.read()] == [mine]
    assert refused == ["duplicate_binding" if kind == "binding" else "ownership"]


def _interleave(
    monkeypatch: pytest.MonkeyPatch,
    module: object,
    name: str,
    other: Callable[[], object],
    *,
    after: bool = False,
) -> None:
    """Run `other` once, just before the first call of `module.name` does its work, or after."""
    original = getattr(module, name)
    state = {"ran": False}

    def wrapped(*args: object, **kwargs: object) -> object:
        first, state["ran"] = not state["ran"], True
        if first and not after:
            other()
        result = original(*args, **kwargs)
        if first and after:
            other()
        return result

    monkeypatch.setattr(module, name, wrapped)
