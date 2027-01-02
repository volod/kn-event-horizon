"""Build and apply a stored plan from KN and one InvenTree instance."""

from collections.abc import Mapping
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kn.db.connection import engine_from_env
from kn.evidence.ranking import Audience
from kn.evidence.reviews import ReviewItem
from kn.evidence.store import record
from kn.interchange.inventree.access import load_config
from kn.interchange.inventree.export.apply import ApplyResult, apply_plan
from kn.interchange.inventree.export.build import build_plan
from kn.interchange.inventree.export.choose import collect
from kn.interchange.inventree.export.creates import CreateLog
from kn.interchange.inventree.export.current import (
    CurrentPlan,
    read_known,
    require_evidence,
    with_classes,
)
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.gates import (
    approval_reference,
    approved_export_profile,
    require_budget,
    require_plan_profile,
    require_readable,
    require_reviewed,
)
from kn.interchange.inventree.export.http import HttpWriter
from kn.interchange.inventree.export.model import ExportPlan
from kn.interchange.inventree.export.outdated import ended_fields
from kn.interchange.inventree.export.pacing import pacing
from kn.interchange.inventree.export.profile import load_export_profile
from kn.interchange.inventree.export.remote import (
    changed_metadata,
    counterpart_objects,
    with_metadata,
)
from kn.interchange.inventree.export.review import FieldHistory
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.inventree.imports.source import reviewed_adapter
from kn.interchange.inventree.instance import resolve_instance
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.release import load_release
from kn.interchange.inventree.session import Connection, probe
from kn.interchange.inventree.snapshots import compare
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.keys import plan_reference
from kn.interchange.ledger.model import FieldOwner, Provenance
from kn.interchange.load import load
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.session import Session

_RIGHTS = "owner_private"
_VERSION = "1"


def export_profile_for(root: Path, instance_id: str, requested: str | None) -> str:
    """The export profile of a plan: the request, else the instance's, else supply."""
    approved = approved_export_profile(load_config(root, instance_id))
    chosen = requested or approved or "supply"
    if approved and chosen != approved:
        raise ExportError("configuration", "use the export profile named by the instance")
    load_export_profile(root, chosen)
    return chosen


def plan_export(
    root: Path,
    data_dir: Path,
    instance_id: str,
    profile_id: str,
    audience: Audience,
) -> dict[str, object]:
    """Write one dry-run plan and return the counts an operator sees."""
    try:
        plan = _planned(root, data_dir, instance_id, profile_id, audience)
    except LedgerError as error:
        raise ExportError("payload_invalid", "the exchange ledger refused a row") from error
    return {
        "blocked": len(plan.blocked),
        "conflicts": len(plan.conflicts),
        "excluded": plan.excluded_rights,
        "instance": plan.instance,
        "objects": len(plan.objects),
        "plan_id": plan.plan_id,
        "requests": plan.estimate["total"],
        "status": "planned",
        "undecided": len(plan.undecided),
    }


def apply_export(root: Path, data_dir: Path, plan_id: str) -> dict[str, object]:
    """Apply one stored plan after the approval and schema gates."""
    try:
        result = _applied(root, data_dir, plan_id)
    except LedgerError as error:
        raise ExportError("payload_invalid", "the exchange ledger refused a row") from error
    return {
        "changed": [asdict(item) for item in result.changed],
        "claims": result.claims,
        "gone": [asdict(item) for item in result.gone],
        "left": [asdict(item) for item in result.left],
        "plan_id": result.plan_id,
        "receipts": len(result.receipts),
        "refused": [asdict(item) for item in result.refused],
        "skipped": result.skipped,
        "status": "applied",
        "waiting": [asdict(item) for item in result.waiting],
    }


def _planned(
    root: Path,
    data_dir: Path,
    instance_id: str,
    profile_id: str,
    audience: Audience,
) -> ExportPlan:
    contract = load(root)
    config = load_config(root, instance_id)
    adapter = reviewed_adapter(root, config, contract)
    export_profile = load_export_profile(root, profile_id)
    instance = resolve_instance(root, data_dir, instance_id)
    live = probe(instance).snapshot()
    require_readable(compare(root, live, str(load_release(root).api_version)))
    known = read_known(
        engine_from_env("loader"), data_dir, instance_id, audience.name, instance.source_id
    )
    snapshot, rows = known.snapshot, known.rows
    owners = _owners(instance_id, adapter, config)
    chosen, _ = collect(snapshot, adapter, owners, audience)
    ended = ended_fields(chosen, rows.bindings, known.last_writes, owners)
    wanted = changed_metadata(chosen, rows.bindings, known.last_writes, ended)
    with Connection(instance, pacing(config)) as connection:
        listed = counterpart_objects(connection, adapter, _page_size(config))
        remotes = with_metadata(connection, adapter, listed, wanted)
    plan = build_plan(
        instance=instance_id,
        export_profile=export_profile,
        adapter=adapter,
        schema_digest=live.digest,
        contract=contract,
        snapshot=snapshot,
        audience=audience,
        owners=owners,
        remotes=remotes,
        bindings=rows.bindings,
        last_writes=known.last_writes,
        history=FieldHistory.of(rows, known.decisions),
        waiting=known.waiting,
        source=instance.source_id,
        stated_roles=known.stated_roles,
        started=CreateLog(Journal(data_dir, instance_id).path.parent).keys(),
    )
    plan = with_classes(plan, snapshot)
    save_plan(data_dir, plan)
    return plan


def _applied(root: Path, data_dir: Path, plan_id: str) -> ApplyResult:
    plan = load_plan(data_dir, plan_id)
    config = load_config(root, plan.instance)
    approval_reference(config)
    require_plan_profile(config, plan.export_profile)
    engine, identities = engine_from_env("loader"), CurrentPlan(plan, data_dir)
    identities.settle(engine)

    def require_current() -> None:
        identities()
        require_evidence(engine, plan)

    require_current()
    contract = load(root)
    adapter = reviewed_adapter(root, config, contract)
    instance = resolve_instance(root, data_dir, plan.instance)
    release = load_release(root)
    live = probe(instance).snapshot()
    require_reviewed(compare(root, live, str(release.api_version)), plan.schema_digest)
    pace = pacing(config)
    require_budget(plan.estimate["total"], pace.max_requests)
    at = datetime.now(UTC)
    session = _session(data_dir, instance.url, plan.instance, plan.plan_id, at, contract)
    with Connection(instance, pace) as connection:
        return apply_plan(
            plan,
            session=session,
            writer=HttpWriter(connection, adapter),
            adapter=adapter,
            owners=_owners(plan.instance, adapter, config),
            at=at,
            origin=f"{instance.url}/api",
            record_reviews=_record,
            require_current=require_current,
        )


def _owners(
    instance_id: str, adapter: InventreeProfile, config: Mapping[str, Any]
) -> tuple[FieldOwner, ...]:
    exchange = config.get("exchange")
    changes = [] if not isinstance(exchange, dict) else exchange.get("field_ownership") or []
    rows = {(row.resource, row.field_id): row for row in adapter.field_owners(instance_id, _RIGHTS)}
    for change in changes:
        key = (str(change["resource"]), str(change["field_id"]))
        owner = change["owner"]
        if key not in rows or owner not in {"kn", "counterpart"}:
            raise ExportError("configuration", "name a field that the adapter profile maps")
        rows[key] = replace(rows[key], owner=owner)
    return tuple(rows[key] for key in sorted(rows))


def _session(
    data_dir: Path,
    url: str,
    instance_id: str,
    plan_id: str,
    at: datetime,
    contract: InterchangeContract,
) -> Session:
    cited = plan_reference(instance_id, plan_id)
    provenance = Provenance(cited, f"{url}/api/", at, _RIGHTS, _VERSION)
    return Session(data_dir, instance_id, contract, provenance)


def _record(items: tuple[ReviewItem, ...]) -> None:
    if not items:
        return
    engine = engine_from_env("loader")
    with engine.begin() as connection:
        record(connection, items)


def _page_size(config: Mapping[str, Any]) -> int:
    access = config.get("access")
    pagination = {} if not isinstance(access, dict) else access.get("pagination") or {}
    size = pagination.get("page_size") if isinstance(pagination, dict) else None
    return size if isinstance(size, int) and size > 0 else 100
