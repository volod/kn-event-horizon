"""Which values KN may have left in a field of the counterpart."""

from datetime import timedelta
from pathlib import Path

import pytest

from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Write
from kn.interchange.sync.sent import Sent, keeps, sent_values
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import RECORDED
from tests.interchange.test_sync_concurrency import (
    FIELD,
    Shared,
    _binding,
    _ready,
)

LATER = RECORDED + timedelta(hours=1)


class Stopped:
    """The apply ends before InvenTree has the value, or before KN has the answer."""

    def write(self, *_: object) -> None:
        raise ConnectionError("stopped")

    def read(self, *_: object) -> str:
        raise ConnectionError("stopped")


def _write(before: object, after: object, at=RECORDED) -> Write:
    base = snapshot("0", None) if before is None else snapshot("1", before)
    return Write(_binding(), FIELD, "kn", base, snapshot("2", after), at, "permitted")


def _stop(session: Session, write: Write) -> None:
    with pytest.raises(ConnectionError):
        session.perform(Stopped(), write)


def _sent(session: Session, until=None) -> tuple[Sent, ...]:
    (found,) = sent_values(session.journal.read(), until).values()
    return found


@pytest.fixture
def session(tmp_path: Path) -> Session:
    found, _, _ = _ready(tmp_path)
    return found


def test_a_confirmed_write_is_the_only_value(session: Session) -> None:
    session.perform(Shared(('"a"',)), _write(None, "a"))
    session.perform(Shared(('"b"',)), _write("a", "b", LATER))
    assert _sent(session) == (Sent("b", LATER, True),)
    assert keeps(_sent(session), "b") and not keeps(_sent(session), "a")
    assert _sent(session, RECORDED) == (Sent("a", RECORDED, True),)


def test_a_stopped_write_leaves_its_value_or_the_one_before(session: Session) -> None:
    session.perform(Shared(('"a"',)), _write(None, "a"))
    _stop(session, _write("a", "b", LATER))
    assert _sent(session) == (Sent("b", LATER, False), Sent("a", RECORDED, True))
    assert not keeps(_sent(session), "b"), "it is not known to be in place"


def test_a_first_write_that_stopped_leaves_its_value_or_nothing(session: Session) -> None:
    _stop(session, _write(None, "a"))
    assert _sent(session) == (Sent("a", RECORDED, False), Sent(None, RECORDED, False))


def test_the_value_of_an_owner_is_never_one_of_kn(session: Session) -> None:
    _stop(session, _write("owner", "a"))
    assert _sent(session) == (Sent("a", RECORDED, False),)


@pytest.mark.parametrize(("answer", "confirmed"), [("a", False), ("rounded", True), ("b", True)])
def test_a_read_back_of_the_replaced_value_confirms_nothing(
    session: Session, answer: str, confirmed: bool
) -> None:
    session.perform(Shared(('"a"',)), _write(None, "a"))
    session.perform(Shared((f'"{answer}"',)), _write("a", "b", LATER))
    assert _sent(session)[0] == Sent("b", LATER, confirmed)
    assert len(_sent(session)) == (1 if confirmed else 2)


def test_a_late_receipt_does_not_make_its_write_the_last(session: Session) -> None:
    _stop(session, first := _write(None, "a"))
    session.perform(Shared(('"b"',)), _write("a", "b", LATER))
    session.perform(Shared(('"b"',)), first)
    assert _sent(session) == (Sent("b", LATER, True),)
