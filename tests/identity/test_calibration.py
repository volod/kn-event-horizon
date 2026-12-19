"""Held-out identity calibration masks authoritative identifiers and applies match gates."""

import json
from pathlib import Path

import pytest

from kn.identity.calibration.evaluate import evaluate_class
from kn.identity.calibration.inventree import samples_from_listed
from kn.identity.calibration.pairs import masked_attributes, pair_sets
from kn.identity.calibration.run import calibrate, enabled_source_ids, load_profiles
from kn.identity.calibration.samples import load_samples
from kn.identity.matching.observe import Key
from tests.identity.calibration_fixtures import lei, organization_pair, organization_samples, sample

ROOT = Path(__file__).resolve().parents[2]


def test_authoritative_identifiers_are_masked_before_scoring() -> None:
    left, right = organization_pair(1)
    profiles = load_profiles(ROOT)
    masked = masked_attributes(profiles["core.organization"], left)
    assert "organization.lei" not in masked
    assert masked["organization.domain"] == left.attributes["organization.domain"]
    pairs = pair_sets((left, right), profiles["core.organization"])
    assert len(pairs.positive) == 1
    assert pairs.positive[0].left.attributes.get("organization.lei") is None


def test_a_disagreeing_discriminator_never_counts_as_an_automatic_link() -> None:
    left, right = organization_pair(2)
    conflict = sample(
        "core.organization",
        right.record.source,
        right.record.key,
        {**right.attributes, "organization.tax_id": "GB-OTHER", "organization.country": "GB"},
        authoritative=right.authoritative,
    )
    left = sample(
        "core.organization",
        left.record.source,
        left.record.key,
        {**left.attributes, "organization.tax_id": "GB-ONE", "organization.country": "GB"},
        authoritative=left.authoritative,
    )
    report = evaluate_class((left, conflict), load_profiles(ROOT)["core.organization"])
    assert report.held_out_positive_pairs == 1
    assert report.auto_link_recall == 0
    assert report.gate == "review_only"


def test_name_only_similarity_never_auto_links() -> None:
    left = sample(
        "core.organization",
        "fixture:left",
        "n1",
        {"organization.name": "Fixture Products", "organization.lei": "LEINAME0001"},
        authoritative=(lei("LEINAME0001"),),
    )
    right = sample(
        "core.organization",
        "fixture:right",
        "n1",
        {"organization.name": "Fixture Product", "organization.lei": "LEINAME0001"},
        authoritative=(lei("LEINAME0001"),),
    )
    report = evaluate_class((left, right), load_profiles(ROOT)["core.organization"])
    assert report.auto_link_recall == 0
    assert report.gate == "review_only"


def test_fewer_than_200_held_out_positives_stay_review_only() -> None:
    report = evaluate_class(organization_samples(12), load_profiles(ROOT)["core.organization"])
    assert report.positive_pairs == 12
    assert report.held_out_positive_pairs == 12
    assert report.gate == "review_only"
    assert report.reason == "held_out_positive_pairs_below_200"


def test_two_hundred_held_out_positives_can_meet_the_precision_gate() -> None:
    report = evaluate_class(organization_samples(200), load_profiles(ROOT)["core.organization"])
    assert report.held_out_positive_pairs == 200
    assert report.auto_link_precision >= 0.99
    assert report.gate == "calibrated"
    assert report.review.precision >= 0
    assert report.link.recall >= 0
    assert report.bands
    assert all(band.count >= 0 for band in report.bands)


def test_reviewer_labels_join_pairs_without_identifiers() -> None:
    left = sample(
        "core.organization",
        "fixture:left",
        "r1",
        {
            "organization.name": "Reviewed Maker Ltd",
            "organization.domain": "reviewed.example.com",
            "organization.country": "GB",
        },
        same_as="fixture:right|r1",
    )
    right = sample(
        "core.organization",
        "fixture:right",
        "r1",
        {
            "organization.name": "Reviewed Maker Ltd",
            "organization.domain": "reviewed.example.com",
            "organization.country": "GB",
        },
    )
    pairs = pair_sets((left, right), load_profiles(ROOT)["core.organization"])
    assert len(pairs.positive) == 1


def test_empty_samples_keep_every_class_review_only(tmp_path: Path) -> None:
    report = calibrate((), data_dir=tmp_path, run_id="empty", project_root=ROOT)
    assert report["classes"]
    assert all(item["gate"] == "review_only" for item in report["classes"].values())
    written = json.loads((tmp_path / "identity-eval" / "empty" / "report.json").read_text())
    assert written["run_id"] == "empty"


def test_sample_file_round_trip(tmp_path: Path) -> None:
    left, right = organization_pair(3)
    path = tmp_path / "samples.jsonl"
    path.write_text(
        "\n".join(json.dumps(item.as_json()) for item in (left, right)) + "\n", encoding="ascii"
    )
    loaded = load_samples(path)
    assert loaded == (left, right)


def test_inventree_listing_maps_natural_keys() -> None:
    listed = {
        "company": {
            "1": {
                "pk": 1,
                "name": "Seed Maker Alpha",
                "website": "https://alpha.example",
                "tax_id": "GB-ALPHA",
                "is_manufacturer": True,
                "is_supplier": False,
            }
        },
        "manufacturer_part": {
            "10": {"pk": 10, "part": 20, "manufacturer": 1, "MPN": "LM358DR", "link": ""}
        },
        "part": {"20": {"pk": 20}},
        "supplier_part": {
            "30": {
                "pk": 30,
                "supplier": 1,
                "SKU": "SKU-1",
                "manufacturer_part": 10,
                "packaging": "Reel",
            }
        },
        "attachment": {},
    }
    rows = samples_from_listed("microelectronics:fixture", listed)
    classes = {item.entity_class for item in rows}
    assert "core.organization" in classes
    assert "core.manufacturer_part" in classes
    part = next(item for item in rows if item.entity_class == "core.manufacturer_part")
    assert part.attributes["part.mpn"] == "LM358DR"
    assert part.authoritative
    organization = next(item for item in rows if item.entity_class == "core.organization")
    assert organization.authoritative[0] == Key(
        namespace="organization.tax_id", issuer="undetermined", value="GB-ALPHA"
    )
    assert part.authoritative[0].namespace == "part.mpn"
    assert part.authoritative[0].issuer == "microelectronics:fixture:company:1"


def test_fitted_weights_remain_a_valid_profile() -> None:
    report = evaluate_class(organization_samples(12), load_profiles(ROOT)["core.organization"])
    assert report.fitted_auto_link_precision is not None
    assert report.fitted_auto_link_recall is not None
    assert report.gate == "review_only"


def test_cli_calibrate_writes_a_report(tmp_path: Path) -> None:
    from kn.cli import main

    left, right = organization_pair(4)
    samples = tmp_path / "samples.jsonl"
    samples.write_text(
        "\n".join(json.dumps(item.as_json()) for item in (left, right)) + "\n", encoding="ascii"
    )
    code = main(
        [
            "--json",
            "identity",
            "--data-dir",
            str(tmp_path),
            "calibrate",
            "--samples",
            str(samples),
            "--run-id",
            "cli",
        ]
    )
    assert code == 0
    written = json.loads((tmp_path / "identity-eval" / "cli" / "report.json").read_text())
    assert written["records"] == 2
    assert written["classes"]["core.organization"]["gate"] == "review_only"


def test_calibration_replays_only_enabled_sources() -> None:
    sources = enabled_source_ids()
    assert "microelectronics:vl-itree" in sources
    assert "microelectronics:kn-inventree-dev" not in sources
    assert "microelectronics:kn-inventree-candidate" not in sources


def test_profiles_are_not_rewritten_by_a_run(tmp_path: Path) -> None:
    before = (ROOT / "contracts/core/identity/match-profiles/organization.json").read_bytes()
    calibrate(organization_samples(4), data_dir=tmp_path, run_id="keep", project_root=ROOT)
    after = (ROOT / "contracts/core/identity/match-profiles/organization.json").read_bytes()
    assert before == after
    profile = json.loads(after)
    assert profile["calibrated"] is False


@pytest.mark.parametrize("payload", ["[]", "{}", "not-json"])
def test_malformed_sample_files_are_refused(tmp_path: Path, payload: str) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(payload + "\n", encoding="ascii")
    with pytest.raises(ValueError):
        load_samples(path)
