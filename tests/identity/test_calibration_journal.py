"""Journal samples take ground truth only from links that a scored match did not decide."""

from pathlib import Path

from kn.identity.calibration.pairs import pair_sets
from kn.identity.calibration.run import load_profiles
from kn.identity.calibration.samples import samples_from_state
from kn.identity.events import Event, event
from kn.identity.model import (
    Attribute,
    Candidate,
    ClassStated,
    FieldHash,
    Identifier,
    Link,
    Match,
    MatchTrace,
    Mint,
    Payload,
    Reclassify,
    SourceKey,
    Version,
)
from kn.identity.state import replay
from tests.identity.calibration_fixtures import NOW
from tests.sample_keys import archive_id

ROOT = Path(__file__).resolve().parents[2]
ORGANIZATION = "core.organization"
PROVEN = "kn:019b76da-a800-7000-8000-000000000101"
SCORED = "kn:019b76da-a800-7000-8000-000000000102"
DIGEST = "a" * 64


def _record(source: str) -> SourceKey:
    return SourceKey(source=source, key="00042")


def _append(events: list[Event], payload: Payload) -> None:
    events.append(
        event(
            payload,
            previous=events[-1] if events else None,
            occurred_at=NOW,
            actor="engine:fixture",
            reason="Test",
            evidence="archive:test",
            decision_ref="decision:test" if isinstance(payload, Reclassify) else None,
        )
    )


def _observe(events: list[Event], kn_id: str, record: SourceKey, name: str) -> None:
    _append(
        events,
        Version(
            record=record,
            version="1",
            content_digest=DIGEST,
            field_hashes=(FieldHash(field_id="organization.name", digest=DIGEST),),
            observed_at=NOW,
            fetch_id=archive_id(f"fetch:{record.source}"),
            archive_record_id=archive_id(f"archive:{record.source}"),
            code_digest=DIGEST,
        ),
    )
    _append(
        events,
        Attribute(
            kn_id=kn_id,
            field_id="organization.name",
            original=name,
            normalized=name.casefold(),
            normalizer="casefold-v1",
            profile_digest=DIGEST,
            record=record,
        ),
    )


def _object(events: list[Event], kn_id: str, anchor: SourceKey, lei: str) -> None:
    _append(events, Mint(kn_id=kn_id, entity_class=ORGANIZATION, anchor=anchor))
    _append(events, Link(record=anchor, kn_id=kn_id, method="minted"))
    _append(
        events,
        Identifier(
            kn_id=kn_id,
            namespace="organization.lei",
            issuer="gleif",
            value=lei,
            authority="authoritative",
            valid_from=NOW,
        ),
    )
    _observe(events, kn_id, anchor, "Acme GmbH")


def _scored(events: list[Event], kn_id: str, record: SourceKey) -> None:
    candidate = Candidate(kn_id=kn_id, features=(), score=12.0, probability=0.97)
    _append(
        events,
        Match(
            record=record,
            profile_digest=DIGEST,
            profile_version="1",
            candidates=(candidate,),
            decision="link",
            selected=kn_id,
            trace=MatchTrace(
                request_digest=DIGEST,
                source_version="1",
                route="scored_match",
                prior=0.5,
                followup_count=1,
            ),
        ),
    )
    _append(
        events,
        Link(
            record=record,
            kn_id=kn_id,
            method="scored_match",
            score=12.0,
            probability=0.97,
            profile_digest=DIGEST,
            profile_version="1",
            match_id=events[-1].event_id,
        ),
    )


def _stated(kn_id: str, source: str) -> ClassStated:
    return ClassStated(kn_id=kn_id, entity_class=ORGANIZATION, record=_record(source))


def _history() -> list[Event]:
    events: list[Event] = []
    _object(events, PROVEN, _record("source:a"), "5299000J2N45DDNE4Y28")
    _append(events, Link(record=_record("source:b"), kn_id=PROVEN, method="authoritative_key"))
    _append(events, _stated(PROVEN, "source:b"))
    _observe(events, PROVEN, _record("source:b"), "ACME GmbH")
    _object(events, SCORED, _record("source:c"), "529900T8BM49AURSDO55")
    _scored(events, SCORED, _record("source:d"))
    _append(events, _stated(SCORED, "source:d"))
    _observe(events, SCORED, _record("source:d"), "Acme Group")
    return events


def test_a_record_linked_by_identifier_shares_its_object_identifiers() -> None:
    samples = {item.record.source: item for item in samples_from_state(replay(_history()))}
    assert samples["source:a"].authoritative == samples["source:b"].authoritative != ()


def test_a_record_of_a_reclassified_object_is_a_sample_of_the_class_that_it_states() -> None:
    history = _history()
    _append(history, Reclassify(kn_id=PROVEN, added="fixture.operator"))
    samples = samples_from_state(replay(history))
    assert {item.entity_class for item in samples} == {ORGANIZATION}
    assert len(samples) == 4


def test_a_scored_link_never_becomes_its_own_ground_truth() -> None:
    samples = samples_from_state(replay(_history()))
    by_source = {item.record.source: item for item in samples}
    assert by_source["source:c"].authoritative == ()
    assert by_source["source:d"].authoritative == ()
    pairs = pair_sets(samples, load_profiles(ROOT)[ORGANIZATION])
    proven = {
        frozenset((pair.left.record.source, pair.right.record.source)) for pair in pairs.positive
    }
    assert proven == {frozenset(("source:a", "source:b"))}
