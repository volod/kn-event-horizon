"""Match decisions and calibration measures do not depend on record keys.

A package import builds record keys from the producer's KN keys, so their order is a key order. The
expected outcomes are literal: they are part of the key-independent baseline of record 0138.
"""

import hashlib
import itertools

import pytest

from kn.identity.calibration.evaluate import evaluate_class
from kn.identity.calibration.model import Sample
from kn.identity.calibration.run import load_profiles
from kn.identity.events import Event
from kn.identity.matching.registry import current_attributes
from kn.identity.matching.resolve import resolve
from kn.identity.model import Attribute, Link, Merge, Mint, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State, replay
from kn.quality.project_root import discover_project_root
from tests.every_case import every_case
from tests.identity.calibration_fixtures import lei
from tests.identity.fixtures import NOW, A, B, fixture_lei
from tests.identity.test_matching import calibrated, observation, profile
from tests.identity.test_state import append
from tests.key_schemes import SCHEMES, archive_id, keys_from

INCOMING = {
    "organization.domain": "fixture-alpha.com",
    "organization.tax_id": "GB-1",
    "organization.country": "GB",
}
# With equal weights for tax ID and country, both records score the same against INCOMING.
OTHER_COUNTRY = {**INCOMING, "organization.country": "DE"}
OTHER_TAX_ID = {**INCOMING, "organization.tax_id": "GB-2"}


def _even(discriminating: str) -> Profile:
    """One weight table for the tax ID and the country, of which one field discriminates."""
    config = calibrated(profile()).model_dump()
    fields = {item["field_id"]: item for item in config["attributes"]}
    shared = fields["organization.country"]["agreements"]
    for field_id in ("organization.tax_id", "organization.country"):
        fields[field_id].update(
            agreements=shared,
            authority="source_qualified",
            discriminating=field_id == discriminating,
        )
    return Profile.model_validate({**config, "link_threshold": 0.85})


def _object(config: Profile, records: list[tuple[str, dict[str, str]]]) -> State:
    """One object that holds the readings of several records."""
    anchor = SourceKey(source="fixture:package", key=records[0][0])
    events = append((), Mint(kn_id=A, entity_class=config.entity_class, anchor=anchor))
    for key, fields in records:
        record = SourceKey(source="fixture:package", key=key)
        events = append(events, Link(record=record, kn_id=A, method="minted"))
        for field_id, raw in fields.items():
            reading = Attribute(
                kn_id=A,
                field_id=field_id,
                original=raw,
                normalized=raw,
                normalizer="identity-v1",
                profile_digest=config.digest,
                record=record,
            )
            events = append(events, reading)
    return replay(events)


# Compared values sort the country before the tax ID, and an agreement before a disagreement. So the
# record that disagrees sorts first in one case and last in the other.
@pytest.mark.parametrize("discriminating", ["organization.tax_id", "organization.country"])
@every_case("scheme", SCHEMES)
def test_an_equal_view_that_disagrees_on_a_discriminator_prevents_a_link(
    scheme: str, discriminating: str
) -> None:
    with keys_from(scheme):
        config = _even(discriminating)
        records = {
            "organization.country": (archive_id(scheme, "country"), OTHER_COUNTRY),
            "organization.tax_id": (archive_id(scheme, "tax"), OTHER_TAX_ID),
        }
        (agreeing,) = (item for field_id, item in records.items() if field_id != discriminating)
        alone = _object(config, [agreeing])
        assert resolve(alone, config, observation(INCOMING)).decision == "link"
        for order in itertools.permutations(records.values()):
            match = resolve(_object(config, list(order)), config, observation(INCOMING))
            assert match.decision == "review"
            (candidate,) = match.candidates
            outcomes = {item.field_id: item.outcome for item in candidate.features}
            assert outcomes[discriminating] == "disagree"


@every_case("scheme", SCHEMES)
def test_equal_views_show_the_same_operands(scheme: str) -> None:
    """Two domains that both disagree, and support that is otherwise equal."""
    with keys_from(scheme):
        config = calibrated(profile())
        name = {"organization.name": "Fixture Alpha"}
        records = [
            (archive_id(scheme, label), {**name, "organization.domain": f"fixture-{label}.com"})
            for label in ("gamma", "beta")
        ]
        incoming = observation({**name, "organization.domain": "fixture-alpha.com"})
        (candidate,) = resolve(_object(config, records), config, incoming).candidates
        shown = {item.field_id: item.right for item in candidate.features}
        assert shown["organization.domain"] == "fixture-beta.com"


def _proven_samples(scheme: str, *, blocked: bool) -> list[Sample]:
    """Pairs that share an identifier and vary in what they state, and unlabeled records."""
    result = []
    for index in range(24):
        attributes = {"organization.country": ("GB", "DE", "FR")[index % 3]}
        if blocked:
            attributes["organization.name"] = f"Maker {index // 6}"
            attributes["organization.domain"] = f"fixture-{index // (2 + index % 2)}.com"
        result.append(
            Sample(
                entity_class="core.organization",
                record=SourceKey(source="fixture:package", key=archive_id(scheme, str(index))),
                version=archive_id(scheme, f"version-{index}"),
                observed_at=NOW,
                attributes=attributes,
                authoritative=(lei(fixture_lei(index // 2)),) if index < 20 else (),
            )
        )
    return result


@pytest.mark.parametrize("blocked", [True, False])
def test_a_calibration_report_is_equal_under_every_key_scheme(blocked: bool) -> None:
    reports = [
        evaluate_class(_proven_samples(scheme, blocked=blocked), profile()).as_json()
        for scheme in SCHEMES
    ]
    assert reports[0]["positive_pairs"] == 10
    assert reports[0]["negative_pairs"]
    assert reports[0]["fitted_auto_link_precision"] is not None
    assert all(report == reports[0] for report in reports)


def _minted(name: str) -> str:
    return f"kn:019b76da-a800-7000-8000-{hashlib.sha256(name.encode()).hexdigest()[:12]}"


def test_the_first_journaled_record_is_shown_after_a_merge() -> None:
    config = load_profiles(discover_project_root())["core.product_model"]
    shared = {"model.manufacturer": _minted("maker"), "model.name": "Fixture Model"}
    families = [_minted("one"), _minted("two")]
    events: tuple[Event, ...] = ()
    for kn_id, key, family in zip((B, A), ("b", "a"), families, strict=True):
        record = SourceKey(source="fixture:package", key=key)
        events = append(events, Mint(kn_id=kn_id, entity_class=config.entity_class, anchor=record))
        events = append(events, Link(record=record, kn_id=kn_id, method="minted"))
        for field_id, raw in {**shared, "model.family": family}.items():
            reading = Attribute(
                kn_id=kn_id,
                field_id=field_id,
                original=raw,
                normalized=raw,
                normalizer="identity-v1",
                profile_digest=config.digest,
                record=record,
            )
            events = append(events, reading)
    state = replay(append(events, Merge(kn_id=B, survivor=A)))
    views = current_attributes(state, {A}, NOW)[A]
    assert [view["model.family"] for view in views] == families
