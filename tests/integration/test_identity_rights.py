"""Names, part numbers and other identity attributes leave KN only with their evidence.

Each part number is searched in the bytes of the package, whose members are stored uncompressed.
"""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.engine.loader import load_records
from kn.engine.mapping.model import MappedRecord
from kn.evidence.ranking import Audience
from kn.identity.journal import Journal
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import Merge, SourceKey
from kn.identity.profiles import load_profiles
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.package_files import read_frame
from tests.integration.harness import ROOT
from tests.integration.stated_records import offer, organization, part, price, stated, substitute
from tests.integration.stated_source import CONTRACT, SOURCE, Record, delivery, ready_source
from tests.integration.test_identity_effects import _change
from tests.integration.withdrawal_cases import Pages, day
from tests.interchange.builders import OFFER, OTHER_PART, PART
from tests.interchange.supply_package import PRODUCER

PUBLIC, PRIVATE = "CC0-1.0", "owner_private"
OPEN, SHARED = Audience(), Audience(rights=frozenset({PUBLIC}))
NO_KEY = "the object has no complete identity attributes of this class"
LEFT_OUT = "the object of this record is left out"


@pytest.fixture
def pages(seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pages:
    return Pages(ready_source(seeded_connection, monkeypatch, tmp_path))


def _licensed(record: Record, number: int, licence: str) -> Record:
    fields = [
        {
            **item,
            "provenance": {**item["provenance"], "licence": licence, "fetched_at": day(number)},
        }
        for item in record["fields"]
    ]
    return {**record, "fields": fields}


def _load(
    pages: Pages,
    mpn: str,
    number: int,
    key: str = "",
    licence: str = PUBLIC,
    kn_id: str = OTHER_PART,
) -> None:
    """A page that states a part."""
    record = _licensed(part(CONTRACT, kn_id, mpn), number, licence)
    pages.source.load(record, key=key, capture=pages.capture(number, key))


def _package(pages: Pages, audience: Audience = OPEN) -> bytes:
    """The package, without the time of its snapshot."""
    snapshot = replace(read_snapshot(pages.connection, "internal"), as_of="2026-06-15T00:00:00Z")
    return build_package(snapshot, CONTRACT, audience, producer_instance_id=PRODUCER)


def _losses(payload: bytes, kn_id: str) -> set[tuple[str, str, str]]:
    return {
        (item["class"], item["kind"], item["reason"])
        for item in read_frame(payload).loss_report["items"]
        if item.get("kn_id") == kn_id
    }


def _rebuilds_give(pages: Pages, *audiences: Audience) -> None:
    before = [_package(pages, audience) for audience in audiences]
    for _ in range(2):
        pages.source.rebuild()
        assert [_package(pages, audience) for audience in audiences] == before


def test_an_audience_without_the_right_gets_no_name_of_the_object(pages: Pages) -> None:
    _load(pages, "PRIVATE-1", 1, licence=PRIVATE)
    shared = _package(pages, SHARED)
    assert b"PRIVATE-1" in _package(pages) and b"PRIVATE-1" not in shared
    assert b"LM358DR" in shared
    missing = ("core.manufacturer_part", "unrepresentable", NO_KEY)
    withheld = ("core.manufacturer_part", "rights_excluded", "rights do not permit this field")
    assert _losses(shared, OTHER_PART) == {missing, withheld}
    _rebuilds_give(pages, OPEN, SHARED)


@pytest.mark.parametrize("last", [PUBLIC, PRIVATE])
def test_an_attribute_that_a_permitted_source_states_stays(pages: Pages, last: str) -> None:
    first = PRIVATE if last == PUBLIC else PUBLIC
    _load(pages, f"MPN-{first}", 1, "a", first)
    _load(pages, f"MPN-{last}", 2, "b", last)
    shared = _package(pages, SHARED)
    assert f"MPN-{PUBLIC}".encode() in shared and f"MPN-{PRIVATE}".encode() not in shared
    assert NO_KEY not in {reason for _, _, reason in _losses(shared, OTHER_PART)}
    _rebuilds_give(pages, OPEN, SHARED)


@pytest.mark.parametrize("purge", [False, True], ids=["withdrawn", "purged"])
def test_a_withdrawn_capture_takes_the_name_of_its_object_along(pages: Pages, purge: bool) -> None:
    _load(pages, "GONE-1", 1)
    pages.source.load(substitute(OTHER_PART, "drop_in", "manufacturer"))
    assert b"GONE-1" in _package(pages)
    pages.withdraw((1, ""), purge=purge)
    left = _package(pages)
    assert b"GONE-1" not in left and b"LM358DR" in left
    assert _losses(left, OTHER_PART) == {("core.manufacturer_part", "unrepresentable", NO_KEY)}
    assert _losses(left, PART) == {("core.substitute_relation", "unrepresentable", LEFT_OUT)}
    _rebuilds_give(pages, OPEN, SHARED)


def test_an_observation_of_an_object_that_is_left_out_is_a_loss(pages: Pages) -> None:
    second = OFFER.replace("c2", "c3")
    private = _licensed({**offer(CONTRACT), "kn_id": second}, 1, PRIVATE)
    pages.source.load(private, {**price(1, "0.42"), "subject_kn_id": second})
    shared = _package(pages, SHARED)
    assert ("core.price_observation", "unrepresentable", LEFT_OUT) in _losses(shared, second)
    assert not _losses(_package(pages), second)
    only = build_package(
        read_snapshot(pages.connection, "internal"),
        CONTRACT,
        SHARED,
        producer_instance_id=PRODUCER,
        classes=frozenset({"core.price_observation"}),
    )
    assert ("core.price_observation", "unrepresentable", LEFT_OUT) in _losses(only, second)


@pytest.mark.parametrize("gone", [1, 2])
def test_a_value_that_a_kept_capture_repeats_stays(pages: Pages, gone: int) -> None:
    _load(pages, "KEPT-1", 1)
    _load(pages, "KEPT-1", 2)
    pages.withdraw((gone, ""))
    assert b"KEPT-1" in _package(pages)
    _rebuilds_give(pages, OPEN)


def test_a_withdrawn_correction_does_not_return_the_name_that_it_replaced(pages: Pages) -> None:
    _load(pages, "OLD-1", 1)
    _load(pages, "NEW-1", 2)
    pages.withdraw((2, ""))
    left = _package(pages)
    assert b"OLD-1" not in left and b"NEW-1" not in left
    assert _losses(left, OTHER_PART) == {("core.manufacturer_part", "unrepresentable", NO_KEY)}
    _rebuilds_give(pages, OPEN)


def test_a_merge_does_not_lend_a_name_to_an_audience_without_the_right(pages: Pages) -> None:
    _load(pages, "PRIVATE-1", 1, licence=PRIVATE)
    _change(pages.source, Merge(kn_id=OTHER_PART, survivor=PART))
    shared = _package(pages, SHARED)
    assert b"PRIVATE-1" not in shared and b"LM358DR" in shared
    assert b"PRIVATE-1" in _package(pages)
    _rebuilds_give(pages, OPEN, SHARED)


def test_a_survivor_states_a_permitted_name_that_it_took_over(pages: Pages) -> None:
    survivor = OTHER_PART.replace("a5", "e5")
    _load(pages, "PRIVATE-1", 1, "a", PRIVATE, survivor)
    _load(pages, "TAKEN-1", 2)
    _change(pages.source, Merge(kn_id=OTHER_PART, survivor=survivor))
    lines = [line for line in read_frame(_package(pages, SHARED)).lines() if survivor in str(line)]
    assert any("TAKEN-1" in str(line) and f'"kn_id":"{survivor}"' in str(line) for line in lines)


LEI = "529900T8BM49AURSDO55"


def _registered(pages: Pages, number: int, key: str, licence: str = PUBLIC) -> str:
    """A page of an organization with a registered number, through the loader of a source."""
    name = f"Registered {key}"
    capture = pages.capture(number, key)
    record = SourceKey(source=SOURCE, key=f"registered-{key}")
    given = _licensed(
        {**organization(CONTRACT), "fields": [stated("organization.name", name)]}, number, licence
    )
    found = delivery(given, key, capture).model_copy(update={"record": record})
    observation = Observation(
        record=record,
        version=str(number),
        observed_at=found.fetched_at,
        attributes=(Reading(field_id="organization.name", value=name),),
        authoritative=(Key(namespace="lei", issuer="fixture", value=LEI),),
    )
    journal = Journal(pages.source.data)
    mapped = MappedRecord("/", "core.organization", observation, found)
    profile = load_profiles(ROOT)["core.organization"]
    load_records(
        pages.connection, journal, pages.archive, [(profile, [mapped])], registered_contracts()
    )
    pages.source.deliveries.append(found)
    owner = journal.state().link_owner(record)
    assert owner is not None
    return owner


def test_an_identifier_stays_while_one_readable_capture_states_it(pages: Pages) -> None:
    """The journal registers it once. The second record only matched the object by it."""
    owner = _registered(pages, 1, "a", PRIVATE)
    assert LEI.encode() in _package(pages) and LEI.encode() not in _package(pages, SHARED)
    assert _registered(pages, 2, "b") == owner
    shared = _package(pages, SHARED)
    assert LEI.encode() in shared and b"Registered a" not in shared
    pages.withdraw((1, "a"))
    assert LEI.encode() in _package(pages, SHARED)
    _rebuilds_give(pages, OPEN, SHARED)
    pages.withdraw((2, "b"))
    left = _package(pages)
    assert LEI.encode() not in left and b"Registered" not in left
    assert _losses(left, owner) == {("core.organization", "unrepresentable", NO_KEY)}
    _rebuilds_give(pages, OPEN, SHARED)


def test_an_export_reads_the_evidence_of_all_objects_at_once(pages: Pages) -> None:
    def reads() -> int:
        found: list[str] = []

        def count(*args: Any) -> None:
            found.append(args[2])

        sa.event.listen(pages.connection, "before_cursor_execute", count)
        read_snapshot(pages.connection, "internal")
        sa.event.remove(pages.connection, "before_cursor_execute", count)
        return len(found)

    before = reads()
    for number in range(1, 6):
        _load(
            pages, f"MPN-{number}", number, kn_id=f"kn:019b76da-a800-7000-8000-00000000010{number}"
        )
    assert reads() == before
