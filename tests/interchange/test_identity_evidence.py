"""Which claim stands behind an identity attribute or an identifier of the journal."""

import json
from typing import Any

import pytest

from kn.evidence.ranking import Audience
from kn.identity.model import SourceKey
from kn.interchange.export.evidenced import (
    Cited,
    Stated,
    permitted,
    readable_attributes,
    readable_identifiers,
)
from kn.interchange.export.identity_origins import Entry, Identities, Origin, identities
from tests.interchange.builders import ORG, PART

FIRST, SECOND = SourceKey(source="one", key="1"), SourceKey(source="two", key="2")
NAME = "organization.name"
KEYS = ((NAME,),)
OPEN, SHARED = Audience(), Audience(rights=frozenset({"open"}))


def _entry(kind: str, evidence: str, decided: bool = False, **payload: Any) -> Entry:
    return Entry(f"{kind}-{evidence}", {"kind": kind, **payload}, evidence, decided)


def _match(record: SourceKey, capture: str, followups: int = 0, **payload: Any) -> Entry:
    given = {"candidates": [], "selected": None, "trace": {"followup_count": followups}, **payload}
    return _entry("match_recorded", capture, record=record.model_dump(), **given)


def _name(record: SourceKey, capture: str, value: str, decided: bool = False) -> Entry:
    named = {"field_id": NAME, "normalizer": "n", "normalized": value, "original": value}
    return _entry(
        "attribute_recorded", capture, decided, kn_id=ORG, record=record.model_dump(), **named
    )


def _number(capture: str, decided: bool = False) -> Entry:
    key = {"namespace": "lei", "issuer": "x", "value": "1", "authority": "authoritative"}
    return _entry(
        "identifier_recorded", capture, decided, kn_id=ORG, valid_from="2026-01-01T00:00:00Z", **key
    )


def _by_number(record: SourceKey, capture: str) -> Entry:
    feature = {"field_id": "authoritative_key", "left": json.dumps(["lei", "x", "1"])}
    candidates = [{"kn_id": ORG, "features": [feature]}, {"kn_id": PART, "features": [feature]}]
    return _match(record, capture, candidates=candidates, selected=ORG)


def _found(*entries: Entry, available: dict[str, str]) -> Identities:
    """Only these captures have claims, with these rights."""
    return identities(
        entries,
        (),
        (),
        lambda wanted: {
            item: Cited(item.capture, available[item.capture], item.record_id)
            for item in wanted
            if item.capture in available
        },
    )


def _names(found: Identities, audience: Audience = OPEN) -> list[str]:
    shown = readable_attributes(found.attributes.get(ORG, ()), KEYS, audience)
    return [item.value["original"] for item in shown.values()]


def test_the_last_readable_statement_of_a_name_stands() -> None:
    entries = _name(FIRST, "a", "Open"), _name(SECOND, "b", "Private")
    found = _found(*entries, available={"a": "open", "b": "private"})
    assert (_names(found), _names(found, SHARED)) == (["Private"], ["Open"])
    assert _names(_found(*entries, available={"a": "open"})) == ["Open"]
    assert _names(_found(*entries, available={})) == []


@pytest.mark.parametrize(
    ("values", "available", "expected"),
    [
        (("Same", "Same"), {"a": "open"}, ["Same"]),
        (("Same", "Same"), {"b": "open"}, ["Same"]),
        (("Old", "New"), {"a": "open"}, []),
        (("Old", "New"), {"b": "open"}, ["New"]),
    ],
)
def test_a_record_states_only_its_latest_name(
    values: tuple[str, str], available: dict[str, str], expected: list[str]
) -> None:
    entries = [_name(FIRST, capture, value) for capture, value in zip("ab", values, strict=True)]
    assert _names(_found(*entries, available=available)) == expected


def test_a_decided_statement_follows_the_capture_that_the_person_was_shown() -> None:
    asked = _match(
        FIRST,
        "a",
        review_observation=json.dumps({"authoritative": [{"namespace": "lei", "value": "1"}]}),
    )
    entries = asked, _name(FIRST, "The two are one", "Name", True), _number("The two are one", True)
    found = _found(*entries, available={"a": "open"})
    assert _names(found) == ["Name"]
    assert len(readable_identifiers(found.identifiers[ORG], SHARED)) == 1
    assert _found(*entries, available={}).identifiers == {}


def test_an_identifier_follows_each_record_that_stated_it() -> None:
    entries = _match(FIRST, "a", 1), _number("a"), _by_number(SECOND, "b")
    for capture in "ab":
        assert ORG in _found(*entries, available={capture: "open"}).identifiers
    assert _found(*entries, available={}).identifiers == {}


def test_an_identifier_does_not_follow_an_unrelated_match() -> None:
    entries = _match(FIRST, "a"), _number("b"), _match(SECOND, "c")
    assert _found(*entries, available={"a": "open", "b": "open", "c": "open"}).identifiers == {}


def test_a_name_that_was_taken_over_fills_no_gap_of_an_own_key() -> None:
    def part(field_id: str, value: str, own: bool) -> Stated:
        return Stated({"field_id": field_id, "original": value}, (Cited("c", "open", "s"),), own)

    keys = (("maker", "mpn"),)
    own, taken = part("mpn", "OWN", True), part("maker", "TAKEN", False)
    assert set(readable_attributes([own, taken], keys, OPEN)) == {"mpn"}
    whole = [own, taken, part("mpn", "TAKEN", False)]
    shown = readable_attributes(whole, keys, OPEN)
    assert {item.value["original"] for item in shown.values()} == {"TAKEN"}


def test_a_value_without_rights_is_for_an_audience_without_a_list() -> None:
    unknown = Cited("c", None, None)
    assert permitted(unknown, OPEN) and not permitted(unknown, SHARED)
    assert Origin("a", "r") != Origin("a", "r", NAME)
