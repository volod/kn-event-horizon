"""What enters a KN key and what does not."""

import json
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from kn_ontology.keys import KeyErrorDetail

from kn.evidence.reviews import ReviewItem
from kn.identity.model import SourceKey
from kn.keys.registry import derive, derived, fits_key
from tests.sample_keys import sample_key

VECTORS = Path(__file__).parents[2] / "src/kn/contracts/resources/keys/kn-vectors.json"
ARCHIVE = "3f2b7c1e-6a5d-5e4f-9a1b-0c2d3e4f5a6b"


@cache
def _vectors() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(VECTORS.read_text(encoding="ascii"))
    return data


def _example(label: str) -> dict[str, Any]:
    fields: dict[str, Any] = json.loads(_vectors()[label]["positive"][0]["raw"])
    return fields


@pytest.mark.parametrize(
    "fetch",
    [
        f"urn:uuid:{ARCHIVE.upper()}",
        f"URN:UUID:{ARCHIVE}",
        ARCHIVE,
        f"urn:uuid:{ARCHIVE.replace('-5e4f-', '-4e4f-')}",
        f"urn:uuid:{ARCHIVE.replace('-9a1b-', '-ca1b-')}",
    ],
    ids=["upper-case", "upper-case-prefix", "no-prefix", "other-version", "other-variant"],
)
@pytest.mark.parametrize("label", ["evidence", "confirmation"])
def test_only_the_archive_spelling_of_a_fetch_id_is_key_input(label: str, fetch: str) -> None:
    with pytest.raises(KeyErrorDetail) as refused:
        derive(label, {**_example(label), "fetch": {"type": "archive", "value": fetch}})
    assert refused.value.category == "type.union"


def test_a_staged_fetch_is_the_other_fetch_reference() -> None:
    staged = derive("stagedfetch", {"snapshot": "a" * 64}).text
    fields = {**_example("evidence"), "fetch": {"type": "staged", "value": staged}}
    assert derive("evidence", fields).text != derive("evidence", _example("evidence")).text
    wrong = {"type": "staged", "value": derive("evidence", fields).text}
    with pytest.raises(KeyErrorDetail) as refused:
        derive("evidence", {**fields, "fetch": wrong})
    assert refused.value.category == "reference.kind"


@pytest.mark.parametrize("label", ["claim", "evidence", "factversion", "parameter"])
def test_an_absent_and_a_null_member_give_one_key(label: str) -> None:
    full = json.loads(_vectors()[label]["positive"][1]["raw"])
    absent = _example(label)
    null = {**dict.fromkeys(full), **absent}
    assert derive(label, null).text == derive(label, absent).text != derive(label, full).text


def test_the_day_of_a_key_is_the_day_of_its_instant() -> None:
    fields = {**_example("claim"), "observed_at": "2026-12-20T23:30:00-02:00"}
    assert (
        derive("claim", fields).day
        == derive("claim", {**fields, "observed_at": "2026-12-21T01:30:00Z"}).day
    )
    assert (
        derive("claim", fields).text
        != derive("claim", {**fields, "observed_at": "2026-12-21T01:30:01Z"}).text
    )


def test_a_large_count_is_exact_key_input() -> None:
    fields = _example("stock")
    keys = {
        derive("stock", {**fields, "quantity": str(quantity)}).text
        for quantity in (2**63 - 1, 2**63 - 2)
    }
    assert len(keys) == 2


def test_a_review_item_has_a_key_for_any_number_of_candidates_in_any_order() -> None:
    # One tied field of a large source; a list of keys would pass the canonical input limit.
    candidates = tuple(sample_key("claim", number) for number in range(5_000))

    def item(keys: tuple[str, ...]) -> str:
        return ReviewItem(
            kind="relation_candidate",
            candidates=keys,
            reason_code="reported_relation",
            opened_by="engine:fixture",
            opened_at=datetime(2026, 1, 1, tzinfo=UTC),
        ).key

    assert item(candidates) == item(candidates[::-1]) != item(candidates[1:])


def test_fitting_texts_leave_room_for_the_rest_of_every_recipe() -> None:
    assert fits_key("a" * 59_000)
    assert not fits_key("a" * 61_000)
    # An escaped character takes six bytes, and one outside the basic plane twelve.
    assert not fits_key("\u0457" * 11_000) and not fits_key("\U0001f680" * 5_100)
    assert not fits_key("a" * 31_000, "b" * 31_000)
    fields = {"reviewer": "person:fixture", "request_id": "a" * 59_000}
    assert derive("hvrequest", fields).text


@pytest.mark.parametrize("label", ["xobject", "xcandidate", "xbinding", "xconflict"])
def test_one_native_id_on_two_counterparts_gives_two_keys(label: str) -> None:
    fields = _example(label)
    here, there = ({**fields, "counterpart": name} for name in ("vl-itree", "kn-inventree-dev"))
    assert derive(label, here).text != derive(label, there).text


def test_one_native_id_in_two_sources_gives_two_records() -> None:
    here, there = (SourceKey(source=name, key="7") for name in ("space:first", "space:second"))
    assert here.record_id != there.record_id


def test_refused_fields_derive_no_key() -> None:
    fields = _example("booksource")
    key = derive("booksource", fields).text
    assert derived("booksource", key, fields)
    assert not derived("booksource", key, {"source_sha256": "b" * 64})
    assert not derived("booksource", key, {"source_sha256": "not a digest"})
