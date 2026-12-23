"""Space seed decisions add missing classes and keep EUSPA segments as concepts."""

from pathlib import Path

from kn.semantic.seeds import reconcile, reviewed_snapshot

ROOT = Path(__file__).resolve().parents[3]
NEW_CLASSES = {
    "space.kb_extension.TariffPlan",
    "space.kb_extension.TariffObservation",
    "space.kb_extension.CoverageObservation",
    "space.kb_extension.ServiceMetric",
    "space.kb_extension.OrbitalElementSet",
    "space.kb_extension.OrbitalShell",
    "space.kb_extension.LaunchPerformance",
    "space.kb_extension.DeliveryPathSegment",
    "space.kb_extension.MaturityAssessment",
    "space.kb_extension.VisibilityStatistic",
    "space.kb_extension.SpaceWeatherObservation",
    "space.kb_extension.SpaceWeatherAlert",
    "space.kb_extension.SystemBandAssignment",
}


def test_reviewed_space_seeds_include_the_canonical_model_classes() -> None:
    terms = {row["id"] for row in reviewed_snapshot()["terms"]}
    assert terms >= NEW_CLASSES
    assert "space.relations.licenses.Organization.Organization" in terms
    assert "space.relations.licenses.Organization.Facility" in terms
    assert not any(item.startswith("space.relations.serves_application.") for item in terms)


def test_pending_space_relations_keep_activity_and_euspa_unmapped_as_classes() -> None:
    _, report, *_ = reconcile(ROOT)
    licenses = next(row for row in report if row["values"].get("relation") == "licenses")
    serves = next(row for row in report if row["values"].get("relation") == "serves_application")
    assert licenses["status"] == "accepted"
    assert serves["status"] == "needs_mapping"
    assert "Activity" in licenses["values"]["allowed_to"]
    assert serves["values"]["allowed_to"] == "EUSPA application segment"
