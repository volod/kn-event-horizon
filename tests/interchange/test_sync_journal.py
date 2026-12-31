"""Journal replay, echo claims, merge redirects and crash recovery."""

from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pytest

from kn.interchange.ledger import project
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import Binding, FieldOwner, Receipt
from kn.interchange.load import load
from kn.interchange.sync.codec import decode, encode
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.model import Counterpart, Observation, Write
from kn.interchange.sync.session import Session
from kn.keys.forms import KeyFormError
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


class Probe:
    """Records counterpart calls. `crash` raises after the write is stored."""

    def __init__(self, *, crash: bool = False) -> None:
        self.crash = crash
        self.writes: list[tuple[str, str, str]] = []
        self.reads = 0
        self.value = ""

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writes.append((resource, key, field_id))
        self.value = value
        if self.crash:
            raise RuntimeError("crash")

    def read(self, resource: str, key: str, field_id: str) -> str:
        self.reads += 1
        return self.value


def _binding(key: str, suffix: str) -> Binding:
    return Binding(
        COUNTERPART,
        RESOURCE,
        CLASS_ID,
        key,
        kn(suffix),
        "1",
        BOUND,
        "active",
        "none",
        None,
        None,
        "permitted",
        claim(suffix),
    )


def _session(tmp: Path) -> Session:
    return Session(tmp, COUNTERPART, load(ROOT), claim("sync"))


def _own(session: Session, owner: str = "kn") -> None:
    session.own(FieldOwner(COUNTERPART, RESOURCE, CLASS_ID, FIELD, owner, "permitted"))


def _observe(
    session: Session,
    binding: Binding,
    base: object,
    kn_value: object,
    counterpart: object,
    last: object | None,
    claim_rank: str = "third_party",
    kn_rank: str = "first_party",
) -> None:
    session.observe(
        Observation(
            binding,
            FIELD,
            base,
            kn_value,
            counterpart,
            last,
            claim_rank,
            kn_rank,
            RECORDED,
        )
    )


def test_replay_reproduces_bindings_and_sync_state(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    session.bind(binding)
    _own(session)
    _observe(session, binding, "old", "new", "old", None)
    catalog = load(ROOT)
    first = project(session.rows(), catalog)
    second = project(session.rows(), catalog)
    assert first == second
    assert first["bindings"][0]["kn_id"] == kn("a1")
    assert first["bindings"][0]["status"] == "active"
    assert first["field_sync"][0]["sync_state"] == "kn_changed"
    assert session.claims() == ()


def test_an_echo_creates_no_claim_and_a_different_value_does(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session, "counterpart")
    _observe(session, binding, "a", "a", "b", "b", "owner_entered", "unranked")
    assert session.claims() == ()
    _observe(session, binding, "a", "a", "c", "b", "owner_entered", "unranked")
    (stored,) = session.claims()
    assert stored.value == value_text("c")
    assert stored.source_rank == "owner_entered"
    assert project(session.rows(), load(ROOT))["field_sync"][0]["sync_state"] == (
        "counterpart_changed"
    )


def test_a_second_active_binding_is_refused(tmp_path: Path) -> None:
    session = _session(tmp_path)
    session.bind(_binding("part:1001", "a1"))
    with pytest.raises(LedgerError, match="keep one active binding") as caught:
        session.bind(_binding("part:1001", "a2"))
    assert caught.value.rule == "duplicate_binding"
    assert "part:" not in str(caught.value)
    with pytest.raises(LedgerError) as same_subject:
        session.bind(_binding("part:1002", "a1"))
    assert same_subject.value.rule == "duplicate_binding"
    assert len(session.rows().bindings) == 1


def test_a_crash_between_call_and_receipt_does_not_call_again(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session)
    probe = Probe(crash=True)
    write = Write(
        binding, FIELD, "kn", snapshot("1", "old"), snapshot("2", "new"), RECORDED, "permitted"
    )
    with pytest.raises(RuntimeError, match="crash"):
        session.perform(probe, write)
    assert len(probe.writes) == 1
    receipt = session.perform(probe, write)
    assert len(probe.writes) == 1
    assert probe.reads == 1
    assert receipt.outcome == "read_back_equal"
    assert receipt.sync_state == "in_sync"
    assert session.perform(probe, write) == receipt
    assert probe.reads == 1
    projected = project(session.rows(), load(ROOT))
    assert projected["receipts"][0]["outcome"] == "read_back_equal"
    assert projected["field_sync"][0]["sync_state"] == "in_sync"


def test_a_completed_write_is_not_sent_again(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session)
    probe: Counterpart = Probe()
    write = Write(
        binding, FIELD, "kn", snapshot("1", "old"), snapshot("2", "new"), RECORDED, "permitted"
    )
    session.perform(probe, write)
    session.perform(probe, write)
    assert len(probe.writes) == 1
    assert probe.reads == 1


def test_a_losing_kn_owned_claim_opens_review_and_does_not_write(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session)
    decision = session.observe(
        Observation(
            binding,
            FIELD,
            "a",
            "a",
            "c",
            "b",
            "unranked",
            "owner_entered",
            RECORDED,
        )
    )
    assert decision.action == "review"
    assert decision.write is False
    (conflict,) = session.rows().conflicts
    assert conflict.kind == "review"
    assert conflict.field_id == FIELD
    assert session.claims()[0].source_rank == "unranked"
    kinds = [kind for kind, _body in session.journal.read()]
    assert "intent" not in kinds
    assert "receipt" not in kinds
    project(session.rows(), load(ROOT))


def test_a_changed_value_is_a_new_write(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session)
    probe = Probe()
    first = Write(
        binding, FIELD, "kn", snapshot("1", "old"), snapshot("2", "new"), RECORDED, "permitted"
    )
    second = Write(
        binding, FIELD, "kn", snapshot("2", "new"), snapshot("3", "later"), RECORDED, "permitted"
    )
    session.perform(probe, first)
    session.perform(probe, second)
    assert len(probe.writes) == 2
    assert probe.reads == 2


def _written(session: Session, *names: str) -> Binding:
    """KN writes one name after another over the first one."""
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session)
    probe = Probe()
    for step, (before, after) in enumerate(pairwise(names)):
        session.perform(
            probe,
            Write(
                binding,
                FIELD,
                "kn",
                snapshot("1", before),
                snapshot("2", after),
                RECORDED,
                "permitted",
                last_receipt=str(step),
            ),
        )
    return binding


def _changed_line(session: Session, number: int, **changes: object) -> None:
    """A person edits one receipt in the journal file."""
    path = session.journal.path
    lines = path.read_text(encoding="ascii").splitlines()
    places = [index for index, line in enumerate(lines) if decode(line)[0] == "receipt"]
    receipt = decode(lines[places[number]])[1]
    assert isinstance(receipt, Receipt)
    lines[places[number]] = encode("receipt", replace(receipt, **changes))  # type: ignore[arg-type]
    path.write_text("".join(line + "\n" for line in lines), encoding="ascii")


def test_a_state_that_returns_is_the_current_one_again(tmp_path: Path) -> None:
    """The third write compares the same values as the first, so its sync line is the same."""
    session = _session(tmp_path)
    _written(session, "a", "b", "a", "b")
    rows = session.rows()
    assert len(project(rows, load(ROOT))["receipts"]) == 3
    assert [row.kn.value for row in rows.sync] == [value_text("b")]
    assert [row.kn.value for row in rows.receipt_sync.values()] == [
        value_text(name) for name in ("b", "a", "b")
    ]


@pytest.mark.parametrize("number", [0, 1, 2], ids=["first", "middle", "last"])
@pytest.mark.parametrize("name", ["base", "kn", "counterpart", "sync_state"])
def test_a_receipt_that_was_changed_by_hand_is_refused(
    tmp_path: Path, number: int, name: str
) -> None:
    """Also one that then agrees with the sync row of another write."""
    session = _session(tmp_path)
    _written(session, "a", "b", "a", "b")
    receipt = session.rows().receipts[number]
    other = receipt.base if name != "base" else receipt.kn
    _changed_line(session, number, **{name: "kn_changed" if name == "sync_state" else other})
    with pytest.raises(LedgerError) as caught:
        project(session.rows(), load(ROOT))
    assert {item.rule for item in caught.value.diagnostics} == {"version"}


def test_a_receipt_without_a_sync_row_before_it_is_refused(tmp_path: Path) -> None:
    session = _session(tmp_path)
    _written(session, "a", "b")
    path = session.journal.path
    lines = path.read_text(encoding="ascii").splitlines()
    sync = next(line for line in lines if decode(line)[0] == "sync")
    kept = [line for line in lines if line != sync]
    path.write_text("".join(line + "\n" for line in (*kept, sync)), encoding="ascii")
    with pytest.raises(LedgerError) as caught:
        project(session.rows(), load(ROOT))
    assert caught.value.rule == "reference"


def test_an_edit_recorded_before_a_stopped_write_resumes_does_not_replace_its_state(
    tmp_path: Path,
) -> None:
    session = _session(tmp_path)
    binding = _written(session, "a", "b")
    probe = Probe(crash=True)
    write = Write(
        binding, FIELD, "kn", snapshot("1", "a"), snapshot("2", "b"), RECORDED, "permitted"
    )
    with pytest.raises(RuntimeError, match="crash"):
        session.perform(probe, write)
    _observe(session, binding, "b", "b", "edit", "b", "owner_entered")
    session.perform(probe, write)
    (current,) = session.rows().sync
    assert (current.sync_state, current.counterpart.value) == ("in_sync", value_text("b"))
    project(session.rows(), load(ROOT))


def test_an_observation_that_changes_nothing_is_not_stored_again(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding("part:1001", "a1")
    session.bind(binding)
    _own(session)
    _observe(session, binding, "a", "a", "c", "a", "owner_entered")
    before = session.journal.read()
    _observe(session, binding, "a", "a", "c", "a", "owner_entered")
    assert session.journal.read() == before


def test_a_symlink_or_a_partial_line_refuses_the_ledger(tmp_path: Path) -> None:
    target = tmp_path / "real"
    target.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        Journal(linked, COUNTERPART).append(())
    session = _session(tmp_path / "sound")
    session.bind(_binding("part:1001", "a1"))
    path = session.journal.path
    path.write_bytes(path.read_bytes() + b"{")
    with pytest.raises(ValueError, match="incomplete"):
        session.journal.read()


def test_a_key_that_no_reader_accepts_is_refused_before_it_is_written(tmp_path: Path) -> None:
    session = _session(tmp_path)
    session.bind(_binding("1", "a1"))
    before = session.journal.read()
    retired = replace(claim("a2"), claim_key="a" * 64)
    with pytest.raises(KeyFormError):
        session.bind(replace(_binding("2", "a2"), provenance=retired))
    assert session.journal.read() == before
