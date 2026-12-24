"""Emit the canonical space ODCS contract and its local reference catalog."""

import json
from pathlib import Path
from typing import Any

from kn.contracts.schemas import RESOURCES
from kn.domains.space.emit import table_document
from kn.domains.space.schema import CONTRACT_ID, CONTRACT_VERSION, STORAGE_SCHEMA, TABLES
from kn.quality.project_root import discover_project_root

REVIEWED = Path("domains/space/contracts")
PACKAGED = RESOURCES / "space"


def contract_document() -> dict[str, Any]:
    return {
        "apiVersion": "v3.1.0",
        "kind": "DataContract",
        "id": CONTRACT_ID,
        "name": "KN canonical space model",
        "version": CONTRACT_VERSION,
        "status": "draft",
        "domain": "space",
        "customProperties": [{"property": "kn.storageSchema", "value": STORAGE_SCHEMA}],
        "schema": [table_document(table) for table in TABLES],
    }


def references_document() -> dict[str, Any]:
    classes = sorted({table.entity_class for table in TABLES if table.entity_class})
    profiles = sorted({table.match_profile for table in TABLES if table.match_profile})
    units, quantities, rules = _unit_symbols()
    return {
        "comparator": {
            "exact": {"description": "kn.identity.matching.comparators"},
            "graded_string": {"description": "kn.identity.matching.comparators"},
            "normalized_exact": {"description": "kn.identity.matching.comparators"},
        },
        "conversionRule": {rule: {"description": "kn.engine.mapping.units"} for rule in rules},
        "dataset": {
            "kn.core.evidence.canonical_facts": {"description": "Selected claim versions."},
            "kn.space.satcom": {
                "description": "SATCOM snapshot projection; never a canonical space fact."
            },
            "kn.space.model": {"description": "Canonical space tables owned by this contract."},
        },
        "entityClass": {item: {"description": "Space ontology class."} for item in classes},
        "mapping": {
            "space.canonical-projection-v1": {
                "description": (
                    "Current canonical facts of a space object projected to its typed row."
                )
            },
            "space.ieee-band-v1": {
                "description": (
                    "Reviewed IEEE letter band from center frequency or stated designation."
                )
            },
            "space.satcom-snapshot-v1": {
                "description": (
                    "Preserve SATCOM snapshot rows; do not reinterpret them as canonical facts."
                )
            },
            "space.visibility-geometry-v1": {
                "description": (
                    "Derived geometric visibility from element sets; never a coverage claim."
                )
            },
        },
        "matchProfile": {
            item: {
                "description": (
                    f"domains/space/contracts/match-profiles/{item.split('.', 1)[1]}.json"
                )
            }
            for item in profiles
        },
        "normalizer": {
            "casefold-v1": {"description": "kn.identity.matching.normalizers"},
            "identifier-v1": {"description": "kn.identity.matching.normalizers"},
            "identity-v1": {"description": "kn.identity.matching.normalizers"},
            "legal-name-v1": {"description": "kn.identity.matching.normalizers"},
            "upper-identifier-v1": {"description": "kn.identity.matching.normalizers"},
        },
        "quantityType": {item: {"description": "kn.engine.mapping.units"} for item in quantities},
        "unit": {item: {"description": "kn.engine.mapping.units"} for item in units},
    }


def _unit_symbols() -> tuple[list[str], list[str], list[str]]:
    declared = [field.unit for table in TABLES for field in table.fields if field.unit]
    units = sorted({unit[0] for unit in declared})
    quantities = sorted({unit[2] for unit in declared})
    rules = sorted({unit[3] for unit in declared})
    return units, quantities, rules


def write_reviewed(root: Path | None = None) -> None:
    """Write reviewed and packaged contract bytes; the two copies stay identical."""
    project = root or discover_project_root()
    reviewed = project / REVIEWED
    reviewed.mkdir(parents=True, exist_ok=True)
    PACKAGED.mkdir(parents=True, exist_ok=True)
    contract = encoded(contract_document())
    references = encoded(references_document())
    (reviewed / "space.odcs.json").write_bytes(contract)
    (reviewed / "references.json").write_bytes(references)
    (PACKAGED / "1.0.0.json").write_bytes(contract)
    (PACKAGED / "references.json").write_bytes(references)


def encoded(value: object) -> bytes:
    """The committed bytes of a reviewed JSON document: ASCII, two-space indent, final newline."""
    return (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode("ascii")
