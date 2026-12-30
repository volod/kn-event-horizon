"""Authored analyst crosswalk from space mission engineering concepts to other schemes and domains.

A row can join two domains, so no domain seed owns it. The packaged file is the one source of the
rows and the evidence that they cite. It never states an official equivalence.
"""

import hashlib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kn.semantic.structure import Snapshot

CROSSWALK_FILE = "space_crosswalk.json"
CROSSWALK_NAMESPACE = "core.space_crosswalk"


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Link(_Row):
    source_id: str = Field(pattern=r"^space\.")
    target_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class PendingLink(_Row):
    """A link to an authored concept of a domain whose vocabulary is not loaded yet."""

    source_id: str = Field(pattern=r"^space\.")
    target_domain: str = Field(min_length=1)
    target_sheet: str = Field(min_length=1)
    target_code: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class CrosswalkFile(_Row):
    format: Literal["kn.semantic.space-crosswalk.v1"]
    authored_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    record: str = Field(min_length=1)
    method: str = Field(min_length=1)
    mapping_type: Literal["analyst_crosswalk"]
    mappings: list[Link] = Field(min_length=1)
    pending: list[PendingLink]


def crosswalk_evidence(resources: Path) -> str:
    return "urn:sha256:" + hashlib.sha256((resources / CROSSWALK_FILE).read_bytes()).hexdigest()


def crosswalk_snapshot(resources: Path) -> Snapshot:
    """Mapping rows with IDs from both endpoints; the merged model checks that these exist."""
    document = CrosswalkFile.model_validate_json((resources / CROSSWALK_FILE).read_bytes())
    evidence = crosswalk_evidence(resources)
    domain, code = CROSSWALK_NAMESPACE.split(".")
    result: Snapshot = {
        "namespaces": [
            {
                "id": CROSSWALK_NAMESPACE,
                "domain": domain,
                "code": code,
                "definition": "Analyst crosswalk from space concepts to other schemes and domains.",
            }
        ],
        "namespace_labels": [
            {"namespace_id": CROSSWALK_NAMESPACE, "locale": "en", "label": CROSSWALK_NAMESPACE}
        ],
        "terms": [],
        "concept_mappings": [],
    }
    for link in document.mappings:
        native = link.source_id.removeprefix("space.") + ":" + link.target_id
        identifier = CROSSWALK_NAMESPACE + "." + native
        result["terms"].append(
            {
                "id": identifier,
                "namespace_id": CROSSWALK_NAMESPACE,
                "code": native,
                "kind": "concept_mapping",
                "status": "draft",
                "definition": link.reason,
            }
        )
        result["concept_mappings"].append(
            {
                "id": identifier,
                "source_id": link.source_id,
                "target_id": link.target_id,
                "mapping_type": document.mapping_type,
                "method": document.method,
                "evidence_id": evidence,
            }
        )
    return result
