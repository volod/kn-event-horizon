"""Identity attributes that name an object by the ID of another instance."""

from pathlib import Path

import pytest

from kn.engine.identities import Request, in_identity_order, named_first, with_named
from kn.engine.references import UnknownObject
from kn.identity.journal import Journal
from kn.identity.matching.ingest import record, review_event
from kn.identity.matching.observe import Observation, Reading
from kn.identity.matching.resolve import resolve
from kn.identity.model import SourceKey
from kn.identity.state import record_key
from tests.identity.test_matching import profile
from tests.identity.tracking_fixtures import SOURCE, T0, link, merge
from tests.sample_keys import archive_id

FOREIGN = "kn:019b76da-a800-7000-8000-0000000000a1"
PART = profile("core.manufacturer_part")
MAKER = SourceKey(source=SOURCE, key="maker")


def _observation(key: str, *names: str) -> Observation:
    """A part whose attributes name the records of `names`."""
    fields = ("part.manufacturer", "part.gtin")
    named = [
        Reading(field_id=field, value=FOREIGN, named=SourceKey(source=SOURCE, key=name))
        for field, name in zip(fields, names, strict=False)
    ]
    return Observation(
        record=SourceKey(source=SOURCE, key=key),
        version="1",
        observed_at=T0,
        attributes=(*named, Reading(field_id="part.mpn", value="LM358")),
    )


def _request(key: str, *names: str) -> Request:
    return PART, _observation(key, *names), archive_id(key)


def _keys(requests: list[Request]) -> list[str]:
    return [item[1].record.key for item in requests]


def test_a_named_record_comes_first_and_the_others_keep_their_order() -> None:
    plain = [_request("b"), _request("a"), _request("b")]
    assert in_identity_order(plain) == plain
    offer, variant = _request("offer", "variant", "maker"), _request("variant", "part")
    part, maker = _request("part", "maker"), _request("maker")
    ordered = _keys(in_identity_order([_request("z"), offer, variant, part, maker, _request("y")]))
    assert (ordered[0], ordered[-1]) == ("z", "y")
    assert ordered.index("maker") < ordered.index("part") < ordered.index("variant")
    assert ordered.index("variant") < ordered.index("offer")
    # A name outside the load needs no place in it.
    assert _keys(in_identity_order([part])) == ["part"]


@pytest.mark.parametrize(
    ("names", "cyclic"),
    [
        ({"a": ["b"], "b": ["c"], "c": []}, False),
        ({"a": ["b", "c"], "b": ["c"], "c": ["outside"]}, False),
        ({"a": ["a"]}, True),
        ({"a": [], "b": ["c"], "c": ["d"], "d": ["b"]}, True),
        ({"a": ["b", "c"], "b": ["c"], "c": ["b"]}, True),
    ],
)
def test_a_cycle_is_found_and_every_key_is_listed_once(
    names: dict[str, list[str]], cyclic: bool
) -> None:
    ordered, found = named_first(names)
    assert found is cyclic
    assert sorted(ordered) == sorted(names)


def test_a_long_chain_of_names_needs_no_deep_stack() -> None:
    length = 20_000
    names = {number: [number + 1] for number in range(length)}
    assert named_first(names) == (list(range(length - 1, -1, -1)), False)


def test_a_name_is_the_local_object_and_the_request_keeps_the_stated_one(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    incoming = _observation("part", "maker")
    with pytest.raises(UnknownObject):
        with_named(journal.state(), PART, incoming)
    # The object of a record that the same load resolves.
    planned = with_named(journal.state(), PART, incoming, {record_key(MAKER): "planned"})
    assert planned.attributes[0].value == "planned"
    first = link(journal, MAKER)
    named = with_named(journal.state(), PART, incoming)
    assert (named.attributes[0].value, named.attributes[0].stated) == (first, FOREIGN)
    assert named.fingerprint(PART.digest) == incoming.fingerprint(PART.digest)
    assert with_named(journal.state(), PART, named) == named
    # A review stores the observation, so it has to read back as it was.
    assert Observation.model_validate_json(named.model_dump_json()) == named
    assert "stated" not in Reading(field_id="part.mpn", value="LM358").model_dump()


def test_a_repeated_observation_names_the_object_as_of_its_decision(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    first, survivor = link(journal, MAKER), link(journal, SourceKey(source=SOURCE, key="twin"))
    incoming, later = _observation("part", "maker"), _observation("later", "maker")
    with journal.locked() as locked:
        named = with_named(locked.state, PART, incoming)
        record(locked, PART, named, actor="fixture", evidence=archive_id("part"))
    merge(journal, first, survivor)
    state = journal.state()
    assert with_named(state, PART, incoming) == named
    assert with_named(state, PART, later).attributes[0].value == survivor


def test_a_question_that_is_asked_again_names_the_present_object(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    first, survivor = link(journal, MAKER), link(journal, SourceKey(source=SOURCE, key="twin"))
    incoming = _observation("part", "maker")
    with journal.locked() as locked:
        named = with_named(locked.state, PART, incoming)
        match = resolve(locked.state, PART, named).model_copy(update={"decision": "review"})
        asked = review_event(
            locked.head, PART, named, match, actor="fixture", evidence=archive_id("part")
        )
        locked.append_batch((asked,))
    assert named.attributes[0].value == first
    merge(journal, first, survivor)
    assert with_named(journal.state(), PART, incoming).attributes[0].value == survivor


def test_a_decision_that_recorded_the_stated_name_is_repeated_as_it_was(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    link(journal, MAKER)
    incoming = _observation("part", "maker")
    with journal.locked() as locked:
        record(locked, PART, incoming, actor="fixture", evidence=archive_id("part"))
    assert with_named(journal.state(), PART, incoming) == incoming


def test_a_stated_id_of_this_instance_names_its_own_object(tmp_path: Path) -> None:
    """A package of this instance is read as one of another producer once the instance is renamed."""
    journal = Journal(tmp_path)
    own = link(journal, SourceKey(source=SOURCE, key="elsewhere"))
    reading = Reading(field_id="part.manufacturer", value=own, named=MAKER)
    incoming = _observation("part").model_copy(update={"attributes": (reading,)})
    assert with_named(journal.state(), PART, incoming).attributes[0].value == own
