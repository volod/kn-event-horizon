"""Project reviewed source proposal cells without interpreting their access claims."""

import re
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from pydantic import Field, StringConstraints

from kn.contracts.diagnostics import ContractError, Location
from kn.contracts.model import canonical
from kn.quality.project_root import discover_project_root
from kn.sources.config import load_runtime_config
from kn.sources.config.schema import CrawlerConfigError
from kn.sources.lifecycle import Decision, Registration, State, registry
from kn.sources.ranks import validate_rank_overrides
from kn.sources.validation import ReviewDocument, read_model

RESOURCES = Path(__file__).parent / "resources"
ACCESS_FIELDS = {
    "space": ("access_format", "api_machine_access", "authentication_cost", "key_limitation"),
    "microelectronics": ("machine_format", "access_conditions", "limit_rule"),
    "gdelt": ("access", "review_status", "limitation"),
}
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

type Cell = str | int | float | bool | None
type ShortText = Annotated[str, StringConstraints(min_length=1)]
type Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Proposal(ReviewDocument):
    file_name: ShortText
    sheet_name: ShortText
    sha256: Digest


class SeedRow(ReviewDocument):
    source_id: str
    source_row: Annotated[int, Field(gt=0)]
    values: dict[str, Cell]


class Seed(ReviewDocument):
    format: Literal["kn.source-catalogue.candidates.v1"]
    domain: Literal["space", "microelectronics", "gdelt"]
    proposal: Proposal
    records: Annotated[list[SeedRow], Field(min_length=1)]


class CatalogueRow(TypedDict):
    source_id: str
    domain: str
    original_id: str | None
    label: str
    priority: str
    cadence: str
    access_notes_json: str
    access_verification: Literal["unverified"]
    lifecycle_state: State
    proposal_workbook: str | None
    proposal_sheet: str | None
    proposal_sha256: str | None
    proposal_row: int | None
    proposal_values_json: str | None
    registration_json: str | None
    lifecycle_decisions_json: str


def _row_text(values: dict[str, Cell], key: str, location: Location) -> str:
    text = values.get(key)
    if not isinstance(text, str) or not text.strip() or CONTROL.search(text):
        raise ContractError(
            (*location, "values", key), "sourceValue", "preserve nonempty single-line source text"
        )
    return text


def _source_row(seed: Seed, row: SeedRow, location: Location) -> CatalogueRow:
    original_id = (
        _row_text(row.values, "id", location) if seed.domain == "microelectronics" else None
    )
    expected_id = f"{seed.domain}:{original_id or f'row-{row.source_row}'}"
    if row.source_id != expected_id:
        raise ContractError(
            (*location, "source_id"), "sourceId", "use the qualified original ID or row locator"
        )
    priority = _row_text(row.values, "priority", location)
    if priority not in {"P0", "P1", "P2"}:
        raise ContractError(
            (*location, "values", "priority"), "sourceValue", "preserve priority P0, P1 or P2"
        )
    notes = {key: _row_text(row.values, key, location) for key in ACCESS_FIELDS[seed.domain]}
    return CatalogueRow(
        source_id=row.source_id,
        domain=seed.domain,
        original_id=original_id,
        label=_row_text(row.values, "resource", location),
        priority=priority,
        cadence=_row_text(row.values, "cadence", location),
        access_notes_json=canonical(notes),
        access_verification="unverified",
        lifecycle_state="candidate",
        proposal_workbook=seed.proposal.file_name,
        proposal_sheet=seed.proposal.sheet_name,
        proposal_sha256=seed.proposal.sha256,
        proposal_row=row.source_row,
        proposal_values_json=canonical(row.values),
        registration_json=None,
        lifecycle_decisions_json="[]",
    )


def read_seed(domain: str, path: Path) -> list[CatalogueRow]:
    """Validate all rows before returning candidates, with a safe location for every error."""
    seed = read_model(path, Seed, (domain,))
    if seed.domain != domain:
        raise ContractError((domain, "domain"), "domain", "use the reviewed seed's owning domain")
    rows: list[CatalogueRow] = []
    seen_ids: set[str] = set()
    seen_rows: set[int] = set()
    for index, record in enumerate(seed.records):
        location = (domain, "records", index)
        row = _source_row(seed, record, location)
        if row["source_id"] in seen_ids or record.source_row in seen_rows:
            raise ContractError(location, "duplicate", "use unique source IDs and proposal rows")
        rows.append(row)
        seen_ids.add(row["source_id"])
        seen_rows.add(record.source_row)
    return sorted(rows, key=lambda row: row["proposal_row"] or 0)


def _registered_row(domain: str, row: Registration) -> CatalogueRow:
    return CatalogueRow(
        source_id=row.source_id,
        domain=domain,
        original_id=None,
        label=row.label,
        priority=row.priority,
        cadence=row.cadence,
        access_notes_json=canonical(row.access_notes),
        access_verification="unverified",
        lifecycle_state="candidate",
        proposal_workbook=None,
        proposal_sheet=None,
        proposal_sha256=None,
        proposal_row=None,
        proposal_values_json=None,
        registration_json=canonical(row.model_dump(include={"approver", "reference", "date"})),
        lifecycle_decisions_json="[]",
    )


def _verify_profile(decision: Decision, location: Location) -> None:
    location = (*location, "profile")
    assert decision.profile is not None
    try:
        root = discover_project_root()
        profile = (root / decision.profile).resolve(strict=True)
        if not profile.is_relative_to(root) or not profile.is_file():
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        raise ContractError(
            location, "lifecycleProfile", "use a readable profile inside the checkout"
        ) from None
    try:
        config = load_runtime_config(profile)
    except CrawlerConfigError as error:
        raise ContractError((*location, *error.location), error.rule, error.hint) from None
    if config["identity"]["source_id"] != decision.source_id:
        raise ContractError(
            (*location, "identity", "source_id"), "sourceId", "use the reviewed source's profile"
        )
    approval = config["approval"]
    if (approval["approver"], approval["reference"]) != (decision.approver, decision.reference):
        raise ContractError(
            (*location, "approval"), "lifecycleApproval", "match the profile approver and reference"
        )


def _domain_catalogue(domain: str, *, validate_profiles: bool) -> list[CatalogueRow]:
    rows = {row["source_id"]: row for row in read_seed(domain, RESOURCES / f"{domain}.json")}
    registrations, history = registry(RESOURCES / f"{domain}-lifecycle.yaml", domain, rows.keys())
    rows.update((row.source_id, _registered_row(domain, row)) for row in registrations)
    for source_id, decisions in history.items():
        location, latest = decisions[-1]
        if validate_profiles and latest.state == "enabled":
            _verify_profile(latest, location)
        row = rows[source_id]
        row["lifecycle_state"] = latest.state
        row["lifecycle_decisions_json"] = canonical(
            [
                decision.model_dump(exclude={"source_id"}, exclude_none=True)
                for _, decision in decisions
            ]
        )
    return list(rows.values())


def reviewed_catalogue(*, validate_profiles: bool = True) -> list[CatalogueRow]:
    """Project the reviewed catalogue and validate rank references against its full ID set."""
    rows = [
        row
        for domain in sorted(ACCESS_FIELDS)
        for row in _domain_catalogue(domain, validate_profiles=validate_profiles)
    ]
    validate_rank_overrides(RESOURCES / "source-ranks.yaml", {row["source_id"] for row in rows})
    return rows
