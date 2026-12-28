"""A part of another producer and a local record of it are one object, in each order of arrival."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.identity.journal import Journal
from kn.identity.matching.ingest import Receipt, submit
from kn.identity.matching.observe import Observation, Reading
from kn.identity.model import Attribute, Match, Merge, SourceKey
from kn.identity.profiles import load_profiles
from kn.interchange import import_load, importer
from kn.interchange.errors import InterchangeError
from kn.interchange.export.query import read_snapshot
from kn.interchange.import_model import IDENTITY_AT
from kn.interchange.package_records import object_source
from kn.quality.project_root import discover_project_root
from tests.identity.test_matching import calibrated
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_references import (
    CONTRACT,
    HOST,
    LATER,
    Receiver,
    _import,
    _local,
    _made,
    _objects,
    _rebuild,
)
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _OTHER, _journal, _organization
from tests.integration.test_package_corrections import _rebuilds_give
from tests.interchange.builders import ORG, OTHER_PART, PART, attribute
from tests.sample_keys import archive_id

MANUFACTURER = "part.manufacturer"
ORGANIZATION = "core.organization"
MPN = "LM358DR"


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


@pytest.fixture
def matching(monkeypatch: pytest.MonkeyPatch) -> None:
    """Profiles that link a scored match, which the shipped ones leave to a review."""
    profiles = {
        name: calibrated(item) for name, item in load_profiles(discover_project_root()).items()
    }
    monkeypatch.setattr(importer, "load_profiles", lambda _: profiles)


def _maker(kn_id: str = ORG, name: str = "Other Instruments") -> dict[str, Any]:
    """An organization that a shared domain identifies, and no identifier of one issuer."""
    domain = f"{name.split()[0].lower()}.com"
    record = _organization(kn_id, name)
    record["identifiers"] = []
    record["identity_attributes"].append(
        attribute(CONTRACT, ORGANIZATION, "organization.domain", domain)
    )
    return record


def _record(receiver: Receiver, class_id: str, key: str, **values: str) -> Receipt:
    """A record of a local source, resolved as the engine resolves it."""
    connection, data, _ = receiver
    prefix = {"core.manufacturer_part": "part", ORGANIZATION: "organization"}[class_id]
    observation = Observation(
        record=SourceKey(source="fixture:local", key=key),
        version="1",
        observed_at=IDENTITY_AT,
        attributes=tuple(
            Reading(field_id=f"{prefix}.{name}", value=value) for name, value in values.items()
        ),
    )
    profile = importer.load_profiles(discover_project_root())[class_id]
    evidence = archive_id(key)
    return submit(
        connection, Journal(data), profile, observation, actor="fixture", evidence=evidence
    )


def _part_record(receiver: Receiver, manufacturer: str) -> Receipt:
    return _record(receiver, "core.manufacturer_part", "part-1", manufacturer=manufacturer, mpn=MPN)


def _exported(connection: Connection) -> dict[str, str]:
    """The manufacturer that the next export states as the identity attribute of each part."""
    return {
        item.kn_id: part["normalized"]
        for item in read_snapshot(connection, "owner_private").objects
        for part in item.attributes
        if part["field_id"] == MANUFACTURER
    }


def _named(receiver: Receiver) -> list[str]:
    """Every manufacturer that the journal holds as an identity attribute."""
    payloads = [item.payload for item in Journal(receiver[1]).state().events]
    return [
        item.original
        for item in payloads
        if isinstance(item, Attribute) and item.field_id == MANUFACTURER
    ]


def _stays(receiver: Receiver, *records: dict[str, Any]) -> None:
    """A repeated import adds nothing, and rebuilds give the same rows from the same journal."""
    connection, data, _ = receiver
    stored, journal = _rows(connection), _journal(data)
    assert _import(receiver, *records) == 0
    assert (_rows(connection), _journal(data)) == (stored, journal)
    _rebuilds_give(connection, data, stored)
    assert _journal(data) == journal


@pytest.mark.usefixtures("matching")
def test_a_local_record_finds_the_part_that_a_package_brought(receiver: Receiver) -> None:
    # The part stands before the organization that it names, as in the class files.
    records = _made(PART, MPN, ORG), _maker()
    _import(receiver, *records)
    maker, part = _local(receiver, ORG), _local(receiver, PART)
    found = _part_record(receiver, maker)
    assert (found.match.decision, found.kn_id) == ("link", part)
    assert _exported(receiver[0]) == {part: maker}
    assert _objects(receiver[0]) == [(part, MANUFACTURER, maker)]
    _stays(receiver, *records)


@pytest.mark.usefixtures("matching")
@pytest.mark.parametrize("earlier", [False, True])
def test_a_package_part_finds_the_local_record(receiver: Receiver, earlier: bool) -> None:
    records = _made(PART, MPN, ORG), _maker()
    if earlier:
        _import(receiver, records[1])
        maker = _local(receiver, ORG)
    else:
        made = _record(
            receiver, ORGANIZATION, "maker-1", name="Other Instruments", domain="other.com"
        )
        assert made.kn_id is not None
        maker = made.kn_id
    part = _part_record(receiver, maker).kn_id
    _import(receiver, *records)
    assert (_local(receiver, ORG), _local(receiver, PART)) == (maker, part)
    assert _exported(receiver[0]) == {part: maker}
    assert _objects(receiver[0]) == [(part, MANUFACTURER, maker)]
    _stays(receiver, *records)


def test_a_shipped_profile_leaves_the_same_part_to_a_review(receiver: Receiver) -> None:
    records = _made(PART, MPN, ORG), _maker()
    _import(receiver, *records)
    maker, part = _local(receiver, ORG), _local(receiver, PART)
    match = _part_record(receiver, maker).match
    assert (match.decision, [item.kn_id for item in match.candidates]) == ("review", [part])


def test_a_refused_part_journals_no_other_identity_of_its_package(receiver: Receiver) -> None:
    _import(receiver, _maker())
    _part_record(receiver, _local(receiver, ORG))
    before = Journal(receiver[1]).read()
    new = _made(OTHER_PART, "LM2904DR", _OTHER), _maker(_OTHER, "Another Maker")
    with pytest.raises(InterchangeError, match="identity needs review"):
        _import(receiver, *new, _made(PART, MPN, ORG))
    # Its own question is the only event (test_package_reviews).
    *kept, asked = Journal(receiver[1]).read()
    assert tuple(kept) == before
    assert isinstance(asked.payload, Match)
    assert asked.payload.record == object_source(HOST, PART)


def test_a_merge_of_the_manufacturer_changes_no_earlier_identity(receiver: Receiver) -> None:
    connection, data, _ = receiver
    makers = _maker(), _maker(_OTHER, "Another Maker")
    part = _made(PART, MPN, ORG)
    _import(receiver, part, *makers)
    first, second = _local(receiver, ORG), _local(receiver, _OTHER)
    assert _named(receiver) == [first]
    _submit(connection, Journal(data), Merge(kn_id=first, survivor=second), "duplicate")
    journal = _journal(data)
    assert _import(receiver, part, *makers) == 0
    assert _journal(data) == journal
    # A part that arrives after the merge names the survivor.
    _import(receiver, _made(OTHER_PART, "LM358PWR", ORG, LATER), as_of=LATER)
    assert _named(receiver) == [first, second]
    stored, journal = _rows(connection)["claims"], _journal(data)
    _rebuild(receiver, ())
    # Only a rebuild or a later load selects the facts of merged objects again, so claims compare.
    assert (_rows(connection)["claims"], _journal(data)) == (stored, journal)
    assert _named(receiver) == [first, second]


@pytest.mark.usefixtures("matching")
def test_a_part_is_found_through_a_manufacturer_that_was_merged(receiver: Receiver) -> None:
    connection, data, _ = receiver
    _import(receiver, _made(PART, MPN, ORG), _maker(), _maker(_OTHER, "Another Maker"))
    first, second = _local(receiver, ORG), _local(receiver, _OTHER)
    _submit(connection, Journal(data), Merge(kn_id=first, survivor=second), "duplicate")
    # The producer changes another attribute. The merge here is no change of the manufacturer.
    changed = _made(PART, MPN, ORG, LATER)
    changed["identity_attributes"].append(
        attribute(CONTRACT, "core.manufacturer_part", "part.package_code", "SOIC-8")
    )
    _import(receiver, changed, as_of=LATER)
    assert _named(receiver) == [first, second]
    part = _local(receiver, PART)
    assert _exported(connection) == {part: second}
    found = _part_record(receiver, second)
    assert (found.match.decision, found.kn_id) == ("link", part)


@pytest.mark.parametrize("stopped_at", [ORG, PART])
def test_an_import_that_stopped_inside_an_identity_is_completed(
    receiver: Receiver, stopped_at: str
) -> None:
    """The journal ends after the match of one record, before the object that the match gives it."""
    connection, data, _ = receiver
    records = _made(PART, MPN, ORG), _maker()
    with pytest.raises(RuntimeError), connection.begin_nested():
        _import(receiver, *records)
        raise RuntimeError("stopped")
    events = Journal(data).state().events
    record = object_source(HOST, stopped_at)
    end = next(
        item.sequence
        for item in events
        if isinstance(item.payload, Match) and item.payload.record == record
    )
    path = Journal(data).path
    path.write_bytes(b"".join(path.read_bytes().splitlines(keepends=True)[:end]))
    assert Journal(data).state().pending_match() is not None
    assert _import(receiver, *records) > 0
    maker, part = _local(receiver, ORG), _local(receiver, PART)
    assert _exported(connection) == {part: maker}
    _stays(receiver, *records)


def test_an_import_from_before_this_rule_still_repeats_and_rebuilds(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its journal holds the ID of the producer as the attribute."""
    records = _made(PART, MPN, ORG), _maker()
    with monkeypatch.context() as patched:
        patched.setattr(import_load, "object_fields", lambda _: frozenset())
        _import(receiver, *records)
    assert _named(receiver) == [ORG]
    _stays(receiver, *records)
    assert _named(receiver) == [ORG]
