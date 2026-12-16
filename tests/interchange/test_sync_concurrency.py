"""Two sessions that perform one write at the same time send it once and keep one receipt."""

from collections.abc import Callable
from pathlib import Path

import pytest

from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.load import load
from kn.interchange.sync import calls
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.model import Intent, Write
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import BOUND, COUNTERPART, RECORDED, RESOURCE, claim, kn

ROOT = Path(__file__).resolve().parents[2]
FIELD = "part.mpn"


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
    first.own(FieldOwner(COUNTERPART, RESOURCE, FIELD, "kn", "permitted"))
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


def _interleave(
    monkeypatch: pytest.MonkeyPatch, module: object, name: str, other: Callable[[], object]
) -> None:
    """Run `other` once, just before the first call of `module.name` does its work."""
    original = getattr(module, name)
    state = {"ran": False}

    def wrapped(*args: object, **kwargs: object) -> object:
        if not state["ran"]:
            state["ran"] = True
            other()
        return original(*args, **kwargs)

    monkeypatch.setattr(module, name, wrapped)
