"""Read converted and authored proposals with checked manifests and durable row locators."""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DOMAINS = ("space", "gdelt", "microelectronics")
AUTHORED_FORMAT = "kn.seed-proposal.authored"


@dataclass(frozen=True)
class Proposal:
    domain: str
    workbook: str
    sheet: str
    row: int
    provenance: dict[str, Any]
    values: dict[str, Any]
    formulas: dict[str, str] = field(default_factory=dict)


def read_proposals(root: Path) -> list[Proposal]:
    """Refuse changed conversions rather than reconciling bytes the manifest never covered."""
    result: list[Proposal] = []
    for domain in DOMAINS:
        manifests = sorted((root / "domains" / domain / "seeds/proposals").glob("*/workbook.json"))
        expected = {"ontology_and_tags_v1"}
        if domain != "gdelt":
            expected.add("data_sources_v1")
        if not expected <= {path.parent.name for path in manifests}:
            raise ValueError("missing proposal workbook")
        for manifest in manifests:
            result.extend(_workbook(root, domain, manifest))
    return result


def _workbook(root: Path, domain: str, manifest: Path) -> list[Proposal]:
    document = json.loads(manifest.read_bytes())
    sheets = document["sheets"]
    expected = {sheet["file"] for sheet in sheets}
    actual = {path.name for path in manifest.parent.glob("*.json") if path != manifest}
    if len(expected) != len(sheets) or expected != actual or document["domain"] != domain:
        raise ValueError("proposal manifest file set or domain mismatch")
    origin = _origin(manifest, document)
    result: list[Proposal] = []
    for sheet in sheets:
        result.extend(_sheet(root, domain, manifest, origin, sheet))
    return result


def _origin(manifest: Path, document: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """What each sheet must state about its source, and what each row keeps in its provenance.

    An authored set has no workbook, so it names its set and task record and never claims a digest.
    """
    if document.get("format") != AUTHORED_FORMAT:
        workbook = {key: document["workbook"][key] for key in ("file_name", "sha256")}
        return workbook, {
            "workbook_file": workbook["file_name"],
            "workbook_sha256": workbook["sha256"],
        }
    name, record = document["proposal_set"], document["authoring"]["record"]
    if "workbook" in document or name != manifest.parent.name or not record:
        raise ValueError("authored proposal names its set and record, and no workbook")
    return (
        {"proposal_set": name, "authoring": "agent_authored"},
        {"proposal_set": name, "record": record},
    )


def _sheet(
    root: Path,
    domain: str,
    manifest: Path,
    origin: tuple[dict[str, str], dict[str, str]],
    sheet: dict[str, Any],
) -> list[Proposal]:
    path = manifest.parent / sheet["file"]
    if path.parent != manifest.parent or path.is_symlink():
        raise ValueError("proposal sheets must be local files")
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    data = json.loads(payload)
    if digest != sheet["sha256"] or data["status"] != "unreviewed_proposal":
        raise ValueError("proposal checksum or status mismatch")
    source = data["source"]
    stated, kept = origin
    if any(source.get(key) != value for key, value in stated.items()):
        raise ValueError("proposal source provenance mismatch")
    if (source["sheet_name"], source["sheet_position"]) != (
        sheet["sheet_name"],
        sheet["sheet_position"],
    ):
        raise ValueError("proposal sheet provenance mismatch")
    rows = data.get("records", data.get("rows", []))
    if len(rows) != sheet.get("record_count", sheet.get("row_count")):
        raise ValueError("proposal row count mismatch")
    result: list[Proposal] = []
    seen: set[int] = set()
    for row in rows:
        number = row["source_row"]
        if not isinstance(number, int) or number < 1 or number in seen:
            raise ValueError("proposal row locator must be a unique positive integer")
        seen.add(number)
        provenance = {
            "file": path.relative_to(root).as_posix(),
            "sha256": digest,
            **kept,
            "sheet": sheet["sheet_name"],
            "row": number,
        }
        result.append(
            Proposal(
                domain,
                manifest.parent.name,
                path.stem,
                number,
                provenance,
                row.get("values", row.get("cells", {})),
                row.get("formulas_not_evaluated", {}),
            )
        )
    return result
