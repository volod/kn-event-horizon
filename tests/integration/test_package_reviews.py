"""A person decides a match of a refused package once, and then the package imports."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine

from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.contracts.registry import registered_contracts
from kn.identity.journal import Journal
from kn.identity.model import Merge, Retire
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.import_execution import PackageLoad, Preview, Writer
from kn.interchange.import_model import VALIDITY_CODE
from kn.interchange.package_records import object_source
from kn.review import operator, queue_store
from kn.review.model import Decision
from kn.review.queue import Item, items
from kn.review.queue_replay import reattach
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.identity.test_identity_operator import Session
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_identities import (
    MANUFACTURER,
    MPN,
    ORGANIZATION,
    _exported,
    _maker,
    _part_record,
    _record,
    _stays,
)
from tests.integration.test_foreign_references import (
    CONTRACT,
    HOST,
    LATER,
    Receiver,
    _import,
    _local,
    _made,
    _rebuild,
)
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _OTHER, _journal
from tests.integration.test_package_subjects import _import as _import_from
from tests.integration.test_package_subjects import _named
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.builders import FETCHED, ORG, OTHER_PART, PART, attribute
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER

OFFERED = "decide its items in kn review list"


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _resolver() -> ContractResolver:
    return ContractResolver.registered(registered_contracts())


def _items(receiver: Receiver) -> list[Item]:
    """The identity items in the order of the journal."""
    connection, data, _ = receiver
    found = items(connection, _resolver(), Journal(data)).values()
    order = list(Journal(data).state().matches)
    shown = [item for item in found if item.kind.startswith("identity_")]
    return sorted(shown, key=lambda item: order.index(str(item.details["match_id"])))


def _decide(
    receiver: Receiver,
    item: Item,
    outcome: str,
    selected: str | None = None,
    predecessors: tuple[str, ...] = (),
) -> Decision:
    connection, data, _ = receiver
    asked = request(
        item,
        selected,
        name=f"{outcome}-{item.item_id[-12:]}-{len(predecessors)}",
        outcome=outcome,
        predecessors=predecessors,
    )
    with connection.begin_nested():
        return submit(
            connection,
            data,
            "microelectronics",
            _resolver(),
            asked,
            lambda: ACTOR,
            lambda: datetime.now(UTC),
        )


def _refused(receiver: Receiver, *records: dict[str, Any], match: str = OFFERED, **at: str) -> None:
    """The refusal archives nothing and changes no row outside the journal of identities."""
    stored = _rows(receiver[0])
    archived = sorted((receiver[2] / "archive").rglob("*"))
    with pytest.raises(InterchangeError, match=match):
        _import(receiver, *records, **at)
    assert _rows(receiver[0]) == stored
    assert sorted((receiver[2] / "archive").rglob("*")) == archived


def _known(receiver: Receiver) -> tuple[str, str]:
    """A manufacturer from an earlier package and a local part of it."""
    _import(receiver, _maker())
    maker = _local(receiver, ORG)
    part = _part_record(receiver, maker).kn_id
    assert part is not None
    return maker, part


def _rebuilt(receiver: Receiver) -> None:
    """A rebuild succeeds and leaves the journal and the claims as they are."""
    stored, journal = _rows(receiver[0]), _journal(receiver[1])
    _rebuild(receiver, ())
    assert (_rows(receiver[0]), _journal(receiver[1])) == (stored, journal)


@pytest.mark.parametrize("outcome", ["accept", "reject"])
def test_a_decided_match_lets_the_package_import(receiver: Receiver, outcome: str) -> None:
    maker, part = _known(receiver)
    records = _made(PART, MPN, ORG), _maker()
    _refused(receiver, *records)
    (item,) = _items(receiver)
    assert (item.kind, item.candidates) == ("identity_match", (part,))
    _rebuilt(receiver)
    # An unanswered question is asked once.
    journal = _journal(receiver[1])
    _refused(receiver, *records)
    assert _journal(receiver[1]) == journal
    _decide(receiver, item, outcome, part if outcome == "accept" else None)
    decided = _local(receiver, PART)
    assert (decided == part) == (outcome == "accept")
    _rebuilt(receiver)
    assert _import(receiver, *records) == 2
    assert _local(receiver, PART) == decided
    assert _exported(receiver[0]) == dict.fromkeys({part, decided}, maker)
    _stays(receiver, *records)


def test_a_part_is_offered_after_the_manufacturer_that_it_names(receiver: Receiver) -> None:
    made = _record(receiver, ORGANIZATION, "maker-1", name="Other Instruments", domain="other.com")
    assert made.kn_id is not None
    part = _part_record(receiver, made.kn_id).kn_id
    records = _made(PART, MPN, ORG), _maker()
    _refused(receiver, *records)
    (maker,) = _items(receiver)
    assert maker.candidates == (made.kn_id,)
    _decide(receiver, maker, "accept", made.kn_id)
    _refused(receiver, *records)
    offered = _items(receiver)[-1]
    assert offered.candidates == (part,)
    _decide(receiver, offered, "accept", part)
    _import(receiver, *records)
    assert (_local(receiver, ORG), _local(receiver, PART)) == (made.kn_id, part)
    _stays(receiver, *records)


def test_every_match_of_a_package_is_offered_at_once(receiver: Receiver) -> None:
    maker, _ = _known(receiver)
    _record(receiver, "core.manufacturer_part", "part-2", manufacturer=maker, mpn="LM2904DR")
    records = _made(PART, MPN, ORG), _made(OTHER_PART, "LM2904DR", ORG), _maker()
    _refused(receiver, *records)
    first, second = _items(receiver)
    _decide(receiver, first, "accept", first.candidates[0])
    # One decision is not enough, and the other question stays the same.
    journal = _journal(receiver[1])
    _refused(receiver, *records)
    assert _journal(receiver[1]) == journal
    _decide(receiver, second, "reject")
    _import(receiver, *records)
    parts = {_local(receiver, PART), _local(receiver, OTHER_PART)}
    assert parts & {first.candidates[0], second.candidates[0]} == {first.candidates[0]}
    _stays(receiver, *records)


def test_a_candidate_that_was_merged_is_offered_as_its_survivor(receiver: Receiver) -> None:
    connection, data, _ = receiver
    maker, part = _known(receiver)
    other = _record(
        receiver, "core.manufacturer_part", "part-2", manufacturer=maker, mpn="LM2904DR"
    ).kn_id
    assert other is not None
    records = _made(PART, MPN, ORG), _maker()
    _refused(receiver, *records)
    _submit(connection, Journal(data), Merge(kn_id=part, survivor=other), "duplicate")
    old = _items(receiver)[0]
    with pytest.raises(ValueError, match="active object"):
        _decide(receiver, old, "accept", part)
    _refused(receiver, *records)
    offered = _items(receiver)[-1]
    assert offered.candidates == (other,)
    _decide(receiver, offered, "accept", other)
    _import(receiver, *records)
    assert _local(receiver, PART) == other
    # Only a rebuild or a later load selects the facts of merged objects again, so claims compare.
    stored, journal = _rows(connection)["claims"], _journal(data)
    assert _import(receiver, *records) == 0
    _rebuild(receiver, ())
    assert (_rows(connection)["claims"], _journal(data)) == (stored, journal)


def test_a_question_without_its_candidate_no_longer_stops_the_package(receiver: Receiver) -> None:
    connection, data, _ = receiver
    _, part = _known(receiver)
    records = _made(PART, MPN, ORG), _maker()
    _refused(receiver, *records)
    _submit(connection, Journal(data), Retire(kn_id=part), "discontinued")
    assert _import(receiver, *records) == 2
    assert _local(receiver, PART) != part
    with pytest.raises(ValueError, match="stale"):
        _decide(receiver, _items(receiver)[0], "accept", part)
    _stays(receiver, *records)


@pytest.mark.parametrize("again", [False, True])
def test_two_refused_packages_of_one_part_need_one_decision(
    receiver: Receiver, again: bool
) -> None:
    _, part = _known(receiver)
    first = _made(PART, MPN, ORG), _maker()
    changed = _made(PART, MPN, ORG, LATER)
    changed["identity_attributes"].append(
        attribute(CONTRACT, "core.manufacturer_part", "part.package_code", "SOIC-8")
    )
    second = changed, _maker()
    _refused(receiver, *first)
    _refused(receiver, *second, as_of=LATER)
    if again:
        # Only the latest question can be decided, so the first package has to ask once more.
        _refused(receiver, *first)
    *old, new = _items(receiver)
    assert len(old) == 1 + again
    for item in old:
        with pytest.raises(ValueError, match="stale"):
            _decide(receiver, item, "accept", part)
    _decide(receiver, new, "accept", part)
    _import(receiver, *second, as_of=LATER)
    _import(receiver, *first)
    assert _local(receiver, PART) == part
    assert _import(receiver, *second, as_of=LATER) == 0
    _stays(receiver, *first)


@pytest.mark.parametrize("outcome", ["accept", "reject"])
def test_a_decision_that_took_effect_is_corrected_by_the_identity_commands(
    receiver: Receiver, outcome: str
) -> None:
    connection, data, _ = receiver
    _, part = _known(receiver)
    records = _made(PART, MPN, ORG), _maker()
    _refused(receiver, *records)
    (item,) = _items(receiver)
    made = _decide(receiver, item, outcome, part if outcome == "accept" else None)
    journal = _journal(data)
    with pytest.raises(ValueError, match="kn identity"):
        if outcome == "accept":
            _decide(receiver, item, "reject", None, (made.decision_id,))
        else:
            _decide(receiver, item, "supersede", part, (made.decision_id,))
    assert _journal(data) == journal
    if outcome == "reject":
        separate = _local(receiver, PART)
        _submit(connection, Journal(data), Merge(kn_id=separate, survivor=part), "same-part")
        _import(receiver, *records)
        assert _local(receiver, PART) == part


@pytest.mark.parametrize("outcome", ["accept", "reject"])
def test_a_decision_without_its_identity_events_is_completed(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    connection, data, _ = receiver
    _, part = _known(receiver)
    records = _made(PART, MPN, ORG), _maker()
    _refused(receiver, *records)
    (item,) = _items(receiver)

    def stopped(*_: object) -> None:
        raise RuntimeError("stopped")

    with monkeypatch.context() as patched:
        patched.setattr(queue_store, "apply_fact_event", stopped)
        patched.setattr("kn.identity.journal.LockedJournal.append_batch", lambda *_: None)
        with pytest.raises(RuntimeError, match="stopped"):
            _decide(receiver, item, outcome, part if outcome == "accept" else None)
    _refused(receiver, *records)
    assert len(_items(receiver)) == 1
    (report,) = reattach(connection, data, _resolver())
    assert report["state"] == "applied"
    assert (_local(receiver, PART) == part) == (outcome == "accept")
    _import(receiver, *records)
    _stays(receiver, *records)


def test_a_rebuild_completes_a_package_that_an_earlier_importer_archived(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, part = _known(receiver)
    records = _made(PART, MPN, ORG), _maker()
    run = PackageLoad.run

    def without_preview(package: PackageLoad, target: Preview | Writer) -> None:
        if isinstance(target, Writer):
            run(package, target)

    with monkeypatch.context() as patched:
        patched.setattr(importer, "capture_code", lambda _: VALIDITY_CODE)
        patched.setattr(PackageLoad, "run", without_preview)
        with pytest.raises(InterchangeError):
            _import(receiver, *records)
    archived = len(list(Archive.configured().iter_metadata()))
    before = len(_rows(receiver[0])["claims"])
    _rebuilt(receiver)
    with pytest.raises(InterchangeError, match=OFFERED):
        _import(receiver, *records)
    (item,) = _items(receiver)
    _decide(receiver, item, "accept", part)
    _rebuild(receiver, ())
    assert len(list(Archive.configured().iter_metadata())) == archived
    assert len(_rows(receiver[0])["claims"]) == before + 2
    assert _local(receiver, PART) == part
    _stays(receiver, *records)


def test_a_rejected_conflict_gives_no_object_and_stays_refused(receiver: Receiver) -> None:
    """Two organizations here hold the identifiers that the package states for one."""
    first, second = _named(ORG, "Other Instruments"), _named(_OTHER, "Another Maker")
    second["identifiers"][0]["namespace"] = "cospar"
    _import(receiver, first, second)
    both = first | {
        "kn_id": PART,
        "identifiers": sorted(
            [*first["identifiers"], *second["identifiers"]], key=lambda item: item["namespace"]
        ),
    }
    _refused(receiver, both)
    (item,) = _items(receiver)
    assert item.kind == "identity_drift"
    assert set(item.candidates) == {_local(receiver, ORG), _local(receiver, _OTHER)}
    _decide(receiver, item, "reject")
    assert Journal(receiver[1]).state().link_owner(object_source(HOST, PART)) is None
    _refused(receiver, both)
    _rebuilt(receiver)


def test_a_match_with_an_object_that_only_the_package_has_is_not_offered(
    receiver: Receiver,
) -> None:
    """A part that this instance knows gets a manufacturer that is new in the package."""
    _import(receiver, _made(PART, MPN, ORG), _maker())
    journal = _journal(receiver[1])
    moved = _made(PART, MPN, _OTHER, LATER)
    for item in moved["identity_attributes"]:
        if item["field_id"] == MANUFACTURER:
            item["original"] = item["normalized"] = _OTHER
    records = moved, _maker(_OTHER, "Another Maker")
    _refused(receiver, *records, match=r"needs review$", as_of=LATER)
    assert _journal(receiver[1]) == journal
    # After the manufacturer has an object here, the match can be decided.
    _import(receiver, records[1], as_of=LATER)
    _refused(receiver, *records, as_of=LATER)
    (item,) = _items(receiver)
    part = _local(receiver, PART)
    assert (item.kind, item.candidates) == ("identity_drift", (part,))
    _decide(receiver, item, "accept", part)
    _import(receiver, *records, as_of=LATER)
    assert _local(receiver, PART) == part
    assert _import(receiver, *records, as_of=LATER) == 0
    _rebuilt(receiver)


def test_an_accepted_change_of_an_own_part_imports(receiver: Receiver) -> None:
    records = _made(PART, MPN, ORG), _maker()
    _own(receiver, *records)
    changed = _made(PART, "LM358PWR", ORG, LATER)
    with pytest.raises(InterchangeError, match=OFFERED):
        _own(receiver, changed, as_of=LATER)
    (item,) = _items(receiver)
    assert item.candidates == (PART,)
    _decide(receiver, item, "accept", PART)
    # The manufacturer is the same value, so only the part number is new.
    assert _own(receiver, changed, as_of=LATER) == 1
    assert _own(receiver, changed, as_of=LATER) == 0
    _rebuilt(receiver)


def _own(receiver: Receiver, *records: dict[str, Any], as_of: str = FETCHED) -> int:
    return _import_from(receiver, *records, producer=PRODUCER, as_of=as_of)


def test_the_commands_offer_decide_and_import(
    committed_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The review survives the transaction of the refused import, and each command finds it."""
    data = _package_paths(monkeypatch, tmp_path)
    data.mkdir(mode=0o700, exist_ok=True)
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("KN_INSTANCE_ID", PRODUCER)
    for module in (operations, importer, operator):
        monkeypatch.setattr(module, "engine_from_env", lambda: committed_engine)
    monkeypatch.setattr(operator, "TTY", Session("yes"))
    path = tmp_path / "part.zip"

    def run(*words: str, status: int = 0) -> dict[str, Any]:
        assert main(["--json", *words]) == status
        return dict(json.loads(caplog.messages[-1]))

    def package(producer: str) -> None:
        records = _made(PART, MPN, ORG), _maker()
        path.write_bytes(seal_package(records, CONTRACT, producer=producer, as_of=FETCHED))

    # An earlier test of this process can have filled the committed database.
    run("db", "rebuild")
    package("first-host")
    run("interchange", "import", str(path))
    package(HOST)
    assert OFFERED in run("interchange", "import", str(path), status=1)["error"]["hint"]
    matches = sa.text("SELECT count(*) FROM identity.matches WHERE decision = 'review'")
    with committed_engine.connect() as connection:
        assert connection.scalar(matches) == 1
    run("db", "rebuild")
    (listed,) = run("review", "list")["items"]
    assert (listed["kind"], listed["state"]) == ("identity_match", "open")
    words = ["--domain", "microelectronics", "--item", listed["item_id"], "--outcome", "reject"]
    words += ["--request-id", "maker-1", "--performed-at", "2026-07-01T12:00:00Z"]
    run("review", "decide", *words, "--reason", "Another company", "--evidence", "review:maker-1")
    # The rejected match is the one of the manufacturer, so the part belongs to another one.
    assert run("interchange", "import", str(path))["claims"] == 3
    assert run("interchange", "import", str(path))["claims"] == 0
    journal = Journal(data).path.read_bytes()
    run("db", "rebuild")
    assert Journal(data).path.read_bytes() == journal
    links = Journal(data).state().link_owner
    for kn_id in (ORG, PART):
        assert links(object_source(HOST, kn_id)) != links(object_source("first-host", kn_id))
