"""Admit an InvenTree instance profile as a source: the crawler blocks and its exchange block.

The adapter profile maps the fields, so the instance profile names the reviewed schema and states
no field mapping of its own. Every check here runs before the first request.
"""

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Any, Never
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kn.archive.model import ArchiveError
from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey
from kn.engine.http.policy import HttpPolicy
from kn.engine.quality.rules import QualityRules
from kn.evidence.ranking import RankTable
from kn.interchange.inventree.capture import RIGHTS
from kn.interchange.inventree.imports.acquire import read_resources
from kn.interchange.inventree.mapping import KEY
from kn.interchange.inventree.profile_checks import check_profile
from kn.interchange.inventree.profiles import InventreeProfile, load_profiles
from kn.interchange.inventree.snapshots import load_stored
from kn.interchange.ledger.checks import counterpart
from kn.interchange.ledger.model import FieldOwner
from kn.interchange.model import InterchangeContract
from kn.review.model import digest
from kn.sources.config.schema import CrawlerConfigError, validate_schema
from kn.sources.config.semantics import validate_semantics

METHOD = "adapter_api"
ENTRY_POINT = "kn.domains.microelectronics.inventree:parse"
OWNER_RANK = "owner_entered"
UPDATED = "updated"
FULL_LISTING = "snapshot_hash"
INCREMENTAL = "updated_since"
QUARANTINE = "quarantine_limit"
# Any exchanged field shows how the rank table ranks the instance.
_RANKED_FIELD = "part.mpn"


@dataclass(frozen=True, slots=True)
class InstanceSource:
    """One admitted instance profile and the adapter profile that it was reviewed with."""

    instance_id: str
    stream: StreamKey
    config: dict[str, Any]
    config_digest: str
    approver: str
    approval_reference: str
    http: HttpPolicy
    page_size: int
    resources: tuple[str, ...]
    adapter: InventreeProfile
    owners: tuple[FieldOwner, ...]
    quality: QualityRules
    # How far before the last seen change an update cursor reads again. None lists everything.
    overlap: timedelta | None
    # The time zone of the server. Its times state none.
    zone: ZoneInfo

    @property
    def request_budget(self) -> int:
        return self.http.max_requests


def admit(config: dict[str, Any], adapter: InventreeProfile) -> InstanceSource:
    """Compile a validated profile. `adapter` is the reviewed mapping that it names."""
    access, exchange = config["access"], config["exchange"]
    instance_id = config["identity"]["source_id"].split(":", 1)[1]
    if counterpart(instance_id, ()):
        _refuse(("identity", "source_id"), "use a lowercase instance ID that starts with a letter")
    if config["approval"]["state"] != "enabled":
        _refuse(("approval", "state"), "an instance import needs an enabled profile")
    if config["parse"]["entry_point"] != ENTRY_POINT:
        _refuse(("parse", "entry_point"), f"use {ENTRY_POINT}")
    if config["mapping"] != {"record_key": [KEY], "fields": []}:
        _refuse(("mapping",), "the adapter profile maps the fields; state only record_key")
    if config["raw"]["format"] != "warc":
        _refuse(("raw", "format"), "archive responses as warc")
    if config["rights"].get("export_policy", RIGHTS) != RIGHTS:
        _refuse(("rights", "export_policy"), f"an instance import is {RIGHTS}")
    if exchange["direction"] == "export":
        _refuse(("exchange", "direction"), "a run reads; include the import direction")
    if any(access["conditional_requests"].values()) or access["redirect_policy"] != "deny":
        _refuse(("access",), "send no conditional request and follow no redirect")
    if access["pagination"]["strategy"] != "offset":
        _refuse(("access", "pagination", "strategy"), "use limit and offset")
    if QUARANTINE in config["quality"]["batch_stop"]:
        _refuse(("quality", "batch_stop"), f"an import reports skipped objects; omit {QUARANTINE}")
    resources = tuple(access["adapter"]["resources"])
    if not read_resources(adapter, resources):
        _refuse(("access", "adapter", "resources"), "allow a resource that the adapter reads")
    approval = config["approval"]
    return InstanceSource(
        instance_id=instance_id,
        stream=StreamKey(config["identity"]["source_id"], DEFAULT_SCOPE, LIVE_NAMESPACE),
        config=config,
        config_digest=digest(config),
        approver=approval["approver"],
        approval_reference=approval["reference"],
        http=HttpPolicy.from_access(access),
        page_size=access["pagination"]["page_size"],
        resources=resources,
        adapter=adapter,
        owners=_owners(instance_id, adapter, exchange["field_ownership"]),
        quality=QualityRules.from_config(config["quality"], ()),
        overlap=_overlap(config["cursor"]),
        zone=_zone(access["adapter"]),
    )


def archived_source(
    config: dict[str, Any], adapter: InventreeProfile, source_id: str
) -> InstanceSource:
    """The source of an archived import, from the profiles in its manifest."""
    validate_schema(config)
    validate_semantics(config, offline_catalogue=False)
    source = admit(config, adapter)
    if source.stream.source_id != source_id:
        raise ArchiveError("inventree_import_scope")
    return source


def reviewed_adapter(
    root: Path, config: dict[str, Any], contract: InterchangeContract
) -> InventreeProfile:
    """The tracked adapter profile with the schema fingerprint that the instance profile names."""
    fingerprint = config["parse"]["schema_fingerprint"]
    adapter = next(
        (item for item in load_profiles(root) if item.schema_digest == fingerprint), None
    )
    if adapter is None:
        _refuse(("parse", "schema_fingerprint"), "name the schema digest of an adapter profile")
    snapshot = load_stored(root, adapter.api_version)
    if snapshot is None:
        _refuse(("parse", "schema_fingerprint"), "track the schema snapshot of the adapter profile")
    check_profile(adapter, snapshot, contract)
    return adapter


def require_owner_rank(source_id: str) -> None:
    """Without the reviewed rank, an owner's values would lose to every ranked source."""
    if RankTable.read().rank(source_id, _RANKED_FIELD) != OWNER_RANK:
        raise CrawlerConfigError(
            ("identity", "source_id"),
            "sourceRank",
            f"rank the instance {OWNER_RANK} in the reviewed source rank table",
        )


def _owners(
    instance_id: str, adapter: InventreeProfile, changes: list[dict[str, str]]
) -> tuple[FieldOwner, ...]:
    """The adapter's default owners with the changes that the instance profile states."""
    rows = {(row.resource, row.field_id): row for row in adapter.field_owners(instance_id, RIGHTS)}
    for index, change in enumerate(changes):
        key = (change["resource"], change["field_id"])
        if key not in rows:
            location = ("exchange", "field_ownership", index)
            _refuse(location, "name a field that the adapter profile maps on this resource")
        rows[key] = replace(rows[key], owner=change["owner"])
    return tuple(rows[key] for key in sorted(rows))


def _overlap(cursor: dict[str, Any]) -> timedelta | None:
    if cursor["strategy"] == FULL_LISTING:
        return None
    if cursor["strategy"] != INCREMENTAL or cursor["field"] != UPDATED:
        _refuse(("cursor",), f"use {FULL_LISTING}, or {INCREMENTAL} with the field {UPDATED}")
    return timedelta(seconds=cursor["overlap_seconds"])


def _zone(adapter: dict[str, Any]) -> ZoneInfo:
    try:
        return ZoneInfo(adapter["timezone"])
    except (KeyError, OSError, ValueError, ZoneInfoNotFoundError):
        _refuse(
            ("access", "adapter", "timezone"), "name the IANA time zone of the InvenTree server"
        )


def _refuse(location: tuple[str | int, ...], hint: str) -> Never:
    raise CrawlerConfigError(location, "instanceProfile", hint)
