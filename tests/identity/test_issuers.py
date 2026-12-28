"""A public identifier is one whoever states it. A private value belongs to its issuer."""

from datetime import timedelta
from pathlib import Path

import pytest

from kn.identity.calibration.model import Sample
from kn.identity.calibration.pairs import components, masked_attributes
from kn.identity.events import event
from kn.identity.journal import Journal
from kn.identity.lineage import target
from kn.identity.matching.observe import Key, Observation
from kn.identity.matching.resolve import resolve
from kn.identity.model import Identifier, Merge, SourceKey
from kn.identity.state import State, replay
from tests.identity.fixtures import LEI
from tests.identity.test_match_ingest import apply
from tests.identity.test_matching import NOW, A, B, append, observation, profile, registry

PUBLIC, PRIVATE = "lei", "vendor_account"


def _held(kn_id: str, namespace: str, issuer: str) -> Identifier:
    return Identifier(
        kn_id=kn_id,
        namespace=namespace,
        issuer=issuer,
        value=LEI,
        authority="authoritative",
        valid_from=NOW - timedelta(days=1),
    )


def _state(*payloads: Identifier | Merge) -> State:
    events = tuple(registry(profile(), [{"attributes": {}}, {"attributes": {}}]).events)
    for payload in payloads:
        events = append(events, payload)
    return replay(events)


def _resolved(state: State, namespace: str, issuer: str) -> tuple[str, str | None]:
    key = Key(namespace=namespace, issuer=issuer, value=LEI)
    incoming = observation({}).model_copy(update={"authoritative": (key,)})
    match = resolve(state, profile(), incoming)
    return match.decision, match.selected


def test_each_issuer_of_a_private_value_has_its_own_object() -> None:
    state = _state(_held(A, PRIVATE, "one"), _held(B, PRIVATE, "two"))
    assert _resolved(state, PRIVATE, "one") == ("link", A)
    assert _resolved(state, PRIVATE, "two") == ("link", B)
    assert _resolved(state, PRIVATE, "three") == ("mint", None)


@pytest.mark.parametrize(("namespace", "issuer"), [(PUBLIC, "two"), (PRIVATE, "one")])
def test_one_identifier_has_one_holder_at_a_time(namespace: str, issuer: str) -> None:
    with pytest.raises(ValueError, match="validity overlaps"):
        _state(_held(A, namespace, "one"), _held(B, namespace, issuer))


def test_a_merge_proof_follows_the_same_rule() -> None:
    def merged(namespace: str) -> State:
        held = _state(_held(A, namespace, "one")).events
        proof = _held(B, namespace, "two")
        if namespace == PUBLIC:
            proof = Identifier.model_validate(
                {**proof.model_dump(), "namespace": "organization.lei", "value": LEI.lower()}
            )
        proven = event(
            Merge(kn_id=B, survivor=A, authoritative=proof),
            previous=held[-1],
            occurred_at=NOW,
            actor="engine:fixture",
            reason="Exact authoritative identity",
            evidence="archive:observation",
        )
        return replay((*held, proven))

    assert merged(PUBLIC).resolve(B) == (A,)
    with pytest.raises(ValueError, match="shared current authoritative identifier"):
        merged(PRIVATE)


@pytest.mark.parametrize(("namespace", "groups"), [(PUBLIC, 1), (PRIVATE, 2)])
def test_calibration_pairs_follow_the_same_rule(namespace: str, groups: int) -> None:
    samples = tuple(
        Sample(
            record=SourceKey(source=issuer, key="1"),
            entity_class="core.organization",
            version="1",
            observed_at=NOW,
            attributes={},
            authoritative=(Key(namespace=namespace, issuer=issuer, value=LEI),),
        )
        for issuer in ("one", "two")
    )
    assert len(set(components(samples).values())) == groups


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("namespace", "value", "alias", "spelling"),
    [
        ("lei", LEI, "lei", LEI.lower()),
        ("lei", LEI, "Organization.LEI", f" {LEI} "),
        ("gtin", "04006381333931", "gtin", "4006381333931"),
        ("gtin", "00036000291452", "part.gtin", "036000291452"),
        ("gtin", "00000096385074", "variant.gtin", " 96385074 "),
        ("cospar", "1998-067A", "space.spacecraft.cospar_id", " 1998-067a "),
        ("norad", "25544", "space.spacecraft.norad_id", " 025544 "),
    ],
)
def test_both_spellings_find_one_holder(
    tmp_path: Path, namespace: str, value: str, alias: str, spelling: str, reverse: bool
) -> None:
    journal = Journal(tmp_path)
    inputs = [
        Observation(
            record=SourceKey(source=source, key="1"),
            observed_at=at,
            version="1",
            authoritative=(Key(namespace=name, value=code, issuer=source),),
        )
        for name, code, source, at in (
            (namespace, value, "one", NOW),
            (alias, spelling, "two", NOW + timedelta(days=1)),
        )
    ]
    if reverse:
        inputs.reverse()
    config = profile()
    first, second = (apply(journal, config, item) for item in inputs)
    assert first.kn_id == second.kn_id and second.match.trace.route == "authoritative_key"
    before = journal.read()
    assert [apply(journal, config, item) for item in inputs] == [first, second]
    assert journal.read() == before
    state = replay(before)
    (held,) = state.identifiers(namespace, value)
    assert held.kn_id == target(state, f"{alias}:{spelling}") == first.kn_id
    assert len(state.identifier_keys) == 1


@pytest.mark.parametrize(
    ("namespace", "value"),
    [
        ("organization.lei", "broken"),
        ("lei", "A" * 20),
        ("lei", LEI[:-1] + "9"),
        ("gtin", "4006381333932"),
        ("part.gtin", "01234"),
        pytest.param("variant.gtin", "x" * 10000, id="oversized"),
        ("cospar", "1998-067"),
        ("norad", "-123"),
        ("norad", "0"),
    ],
)
def test_malformed_public_keys_are_refused(namespace: str, value: str) -> None:
    with pytest.raises(ValueError, match="invalid public identifier"):
        Key(namespace=namespace, issuer="source", value=value)


def test_a_private_namespace_is_never_guessed_from_its_suffix() -> None:
    key = Key(namespace="vendor.lei", issuer="First", value=" Abc ")
    assert key.parts == ("vendor.lei", "First", " Abc ")


@pytest.mark.parametrize("entity", ["manufacturer_part", "orderable_variant"])
def test_gtin_pairs_hide_their_proof_under_every_name(entity: str) -> None:
    config = profile(f"core.{entity}")
    field = "part.gtin" if entity == "manufacturer_part" else "variant.gtin"
    samples = tuple(
        Sample(
            record=SourceKey(source=issuer, key="1"),
            entity_class=config.entity_class,
            version="1",
            observed_at=NOW,
            attributes={field: value},
            authoritative=(Key(namespace=name, issuer=issuer, value=value),),
        )
        for name, issuer, value in (
            (field, "local", "4006381333931"),
            ("gtin", "other", "04006381333931"),
        )
    )
    assert all(masked_attributes(config, sample) == {} for sample in samples)
    assert len(set(components(samples).values())) == 1
