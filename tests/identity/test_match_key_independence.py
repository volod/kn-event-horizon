"""Match decisions and calibration measures do not depend on record keys.

A package import builds record keys from the producer's KN keys, so their order is a key order. The
expected outcomes are literal: they are part of the key-independent baseline of record 0138.
"""

import hashlib
import itertools
import random

import pytest

from kn.identity.calibration.evaluate import evaluate_class
from kn.identity.calibration.folds import grouped_folds
from kn.identity.calibration.measure import threshold
from kn.identity.calibration.model import FOLD_COUNT, Sample
from kn.identity.calibration.pairs import components, latest, pair_sets
from kn.identity.calibration.run import load_profiles
from kn.identity.events import Event
from kn.identity.matching.observe import Key
from kn.identity.matching.registry import current_attributes
from kn.identity.matching.resolve import _best, resolve
from kn.identity.matching.scoring import prepare
from kn.identity.model import Attribute, Link, Merge, Mint, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State, replay
from kn.quality.project_root import discover_project_root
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
@pytest.mark.parametrize("scheme", SCHEMES)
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


@pytest.mark.parametrize("scheme", SCHEMES)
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


@pytest.mark.parametrize("scheme", SCHEMES)
def test_every_equally_scored_candidate_counts_in_a_threshold_measure(scheme: str) -> None:
    with keys_from(scheme):
        config = calibrated(profile())
        rows = latest(
            Sample(
                entity_class=config.entity_class,
                record=SourceKey(source="fixture:package", key=archive_id(scheme, name)),
                version="1",
                observed_at=NOW,
                attributes={"organization.domain": "fixture-alpha.com", "organization.name": name},
            )
            for name in ("Alpha", "Bravo", "Delta")
        )
        named = {item.attributes["organization.name"]: item.record_id for item in rows}
        pairs = {
            tuple(sorted((named[left], named[right]))): match
            for left, right, match in (
                ("Alpha", "Bravo", True),
                ("Alpha", "Delta", False),
                ("Bravo", "Delta", False),
            )
        }
        score = threshold(rows, config, 0.0, pairs)
        assert (score.predicted, score.recall) == (3, 1.0)
        assert score.precision == pytest.approx(1 / 3)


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


@pytest.mark.parametrize("scheme", SCHEMES)
def test_folds_follow_what_the_samples_state(scheme: str) -> None:
    samples = _proven_samples(scheme, blocked=True)
    rows = latest(samples)
    folds = grouped_folds(rows, components(rows))
    chosen = [folds[item.record_id] for item in samples]
    original = _proven_samples(SCHEMES[0], blocked=True)
    known = latest(original)
    expected = grouped_folds(known, components(known))
    assert chosen == [expected[item.record_id] for item in original]
    assert all(chosen[index] == chosen[index + 1] for index in range(0, 20, 2))
    assert len(set(chosen)) > 1


@pytest.mark.parametrize("scheme", SCHEMES)
def test_records_that_state_the_same_follow_their_groups(scheme: str) -> None:
    """The first record's fourth neighbour is in its group, whichever of two equal keys sorts first."""

    def sample(
        name: str, country: str, group: str | None = None, *, proven: bool = False
    ) -> Sample:
        record = SourceKey(source="fixture:package", key=archive_id(scheme, name))
        return Sample(
            entity_class="core.organization",
            record=record,
            version="1",
            observed_at=NOW,
            attributes={"organization.country": country},
            authoritative=(lei(fixture_lei(int(group))),) if proven else (),
            same_as=None if proven or group is None else anchors[group].record_id,
        )

    anchors: dict[str, Sample] = {}
    anchors["1"] = sample("first", "DE", "1", proven=True)
    anchors["2"] = sample("last", "US", "2", proven=True)
    others = [sample(country, country) for country in ("ES", "FR", "GB")]
    equal = [sample(f"equal-{group}", "IT", group) for group in ("1", "2")]
    found = pair_sets([*anchors.values(), *others, *equal], profile())
    assert (len(found.positive), len(found.negative), found.unknown) == (2, 0, 16)


def _gtin(group: int) -> str:
    body = f"{group:07d}"
    total = sum(
        int(digit) * weight for digit, weight in zip(body, (3, 1, 3, 1, 3, 1, 3), strict=True)
    )
    return body + str(-total % 10)


def _parts(seed: int, makers: list[str]) -> list[Sample]:
    """Pairs with a shared GTIN; an inventory states the maker of a part as a KN ID."""
    drawn = random.Random(seed)
    result = []
    for index in range(30):
        group = index // 2
        number = f"MPN{group // 4 if drawn.random() < 0.5 else group}"
        attributes = {
            "part.manufacturer": makers[group % len(makers)],
            "part.mpn": number,
            "part.package_code": drawn.choice(["SOT-23", "QFN", "DIP"]),
        }
        proven = drawn.random() < 0.8
        result.append(
            Sample(
                entity_class="core.manufacturer_part",
                record=SourceKey(source="inventree:fixture", key=f"manufacturer_part:{index}"),
                version="1",
                observed_at=NOW,
                attributes=attributes,
                authoritative=(Key(namespace="part.gtin", issuer="gs1", value=_gtin(group)),)
                if proven
                else (),
            )
        )
    return result


def _minted(name: str) -> str:
    return f"kn:019b76da-a800-7000-8000-{hashlib.sha256(name.encode()).hexdigest()[:12]}"


@pytest.mark.parametrize("blocked", [True, False])
@pytest.mark.parametrize("seed", range(6))
def test_a_report_does_not_depend_on_the_kn_ids_that_records_state(
    seed: int, blocked: bool
) -> None:
    config = load_profiles(discover_project_root())["core.manufacturer_part"]
    if not blocked:
        config = config.model_copy(update={"blocking_keys": (("part.gtin",),)})
    reports = [
        evaluate_class(
            _parts(seed, [_minted(f"{journal}/{maker}") for maker in range(3)]), config
        ).as_json()
        for journal in range(8)
    ]
    assert reports[0]["positive_pairs"]
    assert all(report == reports[0] for report in reports)


def test_kn_ids_in_proofs_and_record_keys_do_not_change_a_report() -> None:
    """Package records whose keys and authoritative values both hold a KN ID, without a block."""
    config = load_profiles(discover_project_root())["core.manufacturer_part"]
    config = config.model_copy(update={"blocking_keys": (("part.gtin",),)})

    def samples(journal: int) -> list[Sample]:
        return [
            Sample(
                entity_class=config.entity_class,
                record=SourceKey(source="fixture:package", key=_minted(f"{journal}/{index}")),
                version="1",
                observed_at=NOW,
                attributes={
                    "part.manufacturer": _minted(f"{journal}/maker-{index % 3}"),
                    "part.package_code": "QFN",
                },
                authoritative=(
                    Key(
                        namespace="fixture.part",
                        issuer="fixture",
                        value=_minted(f"{journal}/proof-{index // 2}"),
                    ),
                ),
            )
            for index in range(20)
        ]

    reports = [evaluate_class(samples(journal), config).as_json() for journal in range(8)]
    assert reports[0]["positive_pairs"] == 10 and reports[0]["negative_pairs"]
    assert all(report == reports[0] for report in reports)


def test_groups_that_state_the_same_spread_over_the_folds() -> None:
    samples = [
        Sample(
            entity_class="core.orderable_variant",
            record=SourceKey(source="inventree:fixture", key=f"variant:{index}"),
            version="1",
            observed_at=NOW,
            attributes={
                "variant.part": _minted(f"part-{index // 2}"),
                "variant.packaging": "reel",
            },
            authoritative=(
                Key(
                    namespace="variant.packaging",
                    issuer=_minted(f"part-{index // 2}"),
                    value="reel",
                ),
            ),
        )
        for index in range(40)
    ]
    rows = latest(samples)
    folds = grouped_folds(rows, components(rows))
    chosen = [folds[item.record_id] for item in samples]
    assert chosen[::2] == chosen[1::2]
    assert {chosen.count(fold) for fold in range(FOLD_COUNT)} == {40 // FOLD_COUNT}


@pytest.mark.parametrize("swapped", [False, True])
def test_equal_views_that_differ_in_a_kn_id_show_the_first_recorded_one(swapped: bool) -> None:
    config = load_profiles(discover_project_root())["core.product_model"]
    families = [_minted("one"), _minted("two")]
    if swapped:
        families.reverse()
    shared = {"model.manufacturer": _minted("maker"), "model.name": "Fixture Model"}
    records = [
        (key, {**shared, "model.family": family})
        for key, family in zip(("b", "a"), families, strict=True)
    ]
    reading = {**shared, "model.family": _minted("three")}
    incoming = observation(reading)
    (candidate,) = resolve(_object(config, records), config, incoming).candidates
    shown = {item.field_id: item.right for item in candidate.features}
    assert shown["model.family"] == families[0]


@pytest.mark.parametrize("swapped", [False, True])
def test_a_kn_id_that_a_profile_writes_in_upper_case_takes_no_part(swapped: bool) -> None:
    path = discover_project_root() / "domains/space/contracts/match-profiles"
    config = Profile.model_validate_json((path / "space_terminal_model.json").read_bytes())
    maker, model = "space.terminal_model.manufacturer_kn_id", "space.terminal_model.model_or_mpn"
    makers = [_minted("one"), _minted("two")]
    if swapped:
        makers.reverse()
    records = [
        (key, {model: "Fixture", maker: stated})
        for key, stated in zip(("b", "a"), makers, strict=True)
    ]
    incoming = observation({model: "Fixture", maker: _minted("three")})
    views = [prepare(config, fields) for _, fields in records]
    left = prepare(config, {item.field_id: item.value for item in incoming.attributes})
    for order in (views, views[::-1]):
        best = _best(config, A, left, order)
        assert best is not None
        shown = {item.field_id: item.right for item in best.features}
        assert shown[maker] == order[0][maker].normalized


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
