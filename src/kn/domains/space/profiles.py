"""Uncalibrated match profiles for canonical space object classes."""

from pathlib import Path
from typing import Any

from kn.domains.space.model import Table
from kn.domains.space.odcs import REVIEWED, encoded
from kn.domains.space.schema import TABLES, field_id
from kn.domains.space.vocab import IDENTITY_WEAK
from kn.quality.project_root import discover_project_root

AGREE = (
    {"outcome": "agree", "m": 0.98, "u": 0.01},
    {"outcome": "disagree", "m": 0.02, "u": 0.99},
)
GRADED = (
    {"outcome": "agree", "m": 0.75, "u": 0.12},
    {"outcome": "similar", "m": 0.2, "u": 0.13},
    {"outcome": "disagree", "m": 0.05, "u": 0.75},
)


def profile_document(table_name: str) -> dict[str, Any]:
    table = next(item for item in TABLES if item.name == table_name)
    if not table.match_profile or not table.entity_class:
        raise ValueError(f"{table_name} has no match profile")
    attributes = [_attribute(table.name, name) for name in table.identity_fields]
    blocking = [[item["field_id"]] for item in attributes if item["discriminating"]]
    if not blocking:
        blocking.append([field_id(table.name, table.identity_fields[0])])
    return {
        "schema_version": 1,
        "profile_id": table.match_profile,
        "version": "1.0.0",
        "entity_class": table.entity_class,
        "blocking_keys": blocking,
        "attributes": attributes,
        "prior": 0.1,
        "review_threshold": 0.35,
        "link_threshold": 0.94,
        "minimum_margin": 0.06,
        "calibrated": False,
    }


def _attribute(table: str, name: str) -> dict[str, Any]:
    weak = name in IDENTITY_WEAK
    return {
        "field_id": field_id(table, name),
        "normalizer": "legal-name-v1" if weak else "upper-identifier-v1",
        "comparator": "graded_string" if weak else "normalized_exact",
        "authority": "weak" if weak else "source_qualified",
        "discriminating": not weak,
        "agreements": list(GRADED if weak else AGREE),
    }


def profile_name(table: Table) -> str:
    """The reviewed profile file name: the match profile ID without its `identity.` prefix."""
    if not table.match_profile:
        raise ValueError(f"{table.name} has no match profile")
    return table.match_profile.split(".", 1)[1] + ".json"


def write_profiles(root: Path | None = None) -> None:
    project = root or discover_project_root()
    directory = project / REVIEWED / "match-profiles"
    directory.mkdir(parents=True, exist_ok=True)
    for table in TABLES:
        if table.match_profile:
            (directory / profile_name(table)).write_bytes(encoded(profile_document(table.name)))
