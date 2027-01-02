"""ODCS document for the registered exchange ledger.

`contracts/core/interchange/ledger.odcs.json` and the registry copy are this document.
"""

import json
from typing import Any

from kn.interchange.ledger.model import (
    ACTIONS,
    APPROVAL_DECISIONS,
    BINDING_STATUSES,
    CONFLICT_KINDS,
    LOSS_KINDS,
    OWNERS,
    PLAN_STATUSES,
    RECEIPT_OUTCOMES,
    REDIRECT_STATES,
    RIGHTS,
    SYNC_STATES,
)
from kn.interchange.ledger.roles import identity, native_type
from kn.interchange.model import ATTRIBUTIONS, PURPOSES

CONTRACT_ID = "kn.core.interchange"
SCHEMA = "interchange"


def document() -> dict[str, Any]:
    """The storage contract, including every later receipt column."""
    return {
        "apiVersion": "v3.1.0",
        "kind": "DataContract",
        "id": CONTRACT_ID,
        "name": "KN exchange ledger",
        "version": "1.0.0",
        "status": "draft",
        "customProperties": [{"property": "kn.storageSchema", "value": SCHEMA}],
        "schema": [
            _bindings(),
            _owners(),
            _sync(),
            _plans(),
            _operations(),
            _approvals(),
            _conflicts(),
            _receipts(),
        ],
    }


def render() -> str:
    """Pretty JSON with a trailing newline, stable enough to commit."""
    return json.dumps(document(), indent=2, ensure_ascii=True) + "\n"


def _field(
    table: str,
    name: str,
    logical: str,
    description: str,
    *,
    required: bool = True,
    primary: bool = False,
    enum: tuple[str, ...] = (),
    foreign: tuple[str, str] | None = None,
) -> dict[str, Any]:
    declared = identity(table, name)
    properties: list[dict[str, Any]] = [
        {"property": "kn.fieldId", "value": f"interchange.{table}.{name}"},
        *declared,
    ]
    if enum:
        properties.append({"property": "kn.enum", "value": list(enum)})
    if foreign:
        target, target_field = foreign
        properties.append(
            {
                "property": "kn.foreignKey",
                "value": {
                    "table": target,
                    "fields": [name],
                    "targetFields": [target_field],
                },
            }
        )
    return {
        "name": name,
        "logicalType": logical,
        **native_type(declared),
        "required": required,
        "primaryKey": primary,
        "customProperties": properties,
        "description": description,
    }


def _index(
    name: str,
    fields: tuple[str, ...],
    *,
    unique: bool,
    where_null: str | None = None,
    nulls_equal: bool = False,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "name": name,
        "fields": list(fields),
        "method": "btree",
        "unique": unique,
    }
    if where_null is not None:
        item["whereNull"] = where_null
    if nulls_equal:
        # Two active templates of one field conflict although neither has a KN ID.
        item["nullsNotDistinct"] = True
    return item


def _presence(name: str, fields: tuple[str, ...]) -> dict[str, Any]:
    return {"name": name, "rule": "all_or_none", "fields": list(fields)}


def _table(
    name: str,
    description: str,
    fields: list[dict[str, Any]],
    *,
    indexes: list[dict[str, Any]] | None = None,
    presence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    record = [item["customProperties"][0]["value"] for item in fields]
    custom: list[dict[str, Any]] = [
        {
            "property": "kn.humanVerification",
            "value": {
                "strategy": "external",
                "resolver": "contract-v1",
                "recordFields": record,
                "fieldContexts": {},
                "defaultFieldContext": "record",
            },
        }
    ]
    if presence:
        custom.append({"property": "kn.presence", "value": presence})
    if indexes:
        custom.append({"property": "kn.index", "value": indexes})
    return {
        "name": name,
        "logicalType": "object",
        "physicalType": "table",
        "description": description,
        "properties": fields,
        "customProperties": custom,
    }


def _provenance(table: str) -> list[dict[str, Any]]:
    return [
        _field(table, "claim_key", "string", "Key of the claim or record that this row cites"),
        _field(table, "origin_uri", "string", "Redacted origin URI with no userinfo"),
        _field(table, "fetched_at", "timestamp", "UTC instant the cited record was fetched"),
        _field(table, "licence", "string", "Licence token of the cited record"),
        _field(
            table,
            "record_version",
            "string",
            "Version of the cited record, or the digest of its capture",
        ),
    ]


def _bindings() -> dict[str, Any]:
    table = "bindings"
    return _table(
        table,
        "Counterpart bindings. An active binding leaves ended_at null.",
        [
            _field(table, "binding_id", "string", "Deterministic binding id", primary=True),
            _field(table, "counterpart_id", "string", "Synthetic counterpart instance id"),
            _field(table, "resource", "string", "Counterpart resource name"),
            _field(table, "class_id", "string", "Interchange class id of the bound KN object"),
            _field(table, "counterpart_key", "string", "Counterpart object key"),
            _field(
                table,
                "kn_id",
                "string",
                "Subject KN ID; null when the binding is a parameter template",
                required=False,
            ),
            _field(
                table,
                "series",
                "string",
                "Digest of the conditions or template field; empty for an object",
            ),
            _field(
                table,
                "template_key",
                "string",
                "Counterpart key of the template that KN gave to an observation; null without one",
                required=False,
            ),
            _field(table, "binding_version", "string", "Binding generation"),
            _field(table, "bound_at", "timestamp", "UTC instant the binding was recorded"),
            _field(table, "status", "string", "Binding status", enum=BINDING_STATUSES),
            _field(table, "redirect_state", "string", "Redirect state", enum=REDIRECT_STATES),
            _field(
                table,
                "redirect_kn_id",
                "string",
                "KN ID the binding redirects to",
                required=False,
            ),
            _field(
                table, "ended_at", "timestamp", "UTC instant the binding closed", required=False
            ),
            _field(table, "rights", "string", "Rights profile of the binding", enum=RIGHTS),
            *_provenance(table),
        ],
        indexes=[
            _index(
                "bindings_active_object_idx",
                ("counterpart_id", "resource", "counterpart_key"),
                unique=True,
                where_null="ended_at",
            ),
            _index(
                "bindings_active_subject_idx",
                ("kn_id", "counterpart_id", "resource", "series"),
                unique=True,
                where_null="ended_at",
                nulls_equal=True,
            ),
        ],
    )


def _owners() -> dict[str, Any]:
    table = "field_owners"
    return _table(
        table,
        "One owner for each mapped interchange field of a counterpart resource.",
        [
            _field(table, "counterpart_id", "string", "Counterpart instance id", primary=True),
            _field(table, "resource", "string", "Counterpart resource name", primary=True),
            _field(table, "class_id", "string", "Interchange class id of the field"),
            _field(table, "field_id", "string", "Interchange field ID", primary=True),
            _field(table, "owner", "string", "Field owner", enum=OWNERS),
            _field(table, "rights", "string", "Rights profile of the field", enum=RIGHTS),
        ],
    )


def _versions(table: str, prefix: str, description: str) -> list[dict[str, Any]]:
    return [
        _field(table, f"{prefix}_version", "string", f"{description} version"),
        _field(table, f"{prefix}_hash", "string", f"SHA-256 of the {description} value"),
        _field(table, f"{prefix}_value", "string", f"Canonical JSON {description} value"),
    ]


def _sync() -> dict[str, Any]:
    table = "field_sync"
    return _table(
        table,
        "Base, KN and counterpart versions and hashes for one bound field.",
        [
            _field(
                table,
                "binding_id",
                "string",
                "Binding that holds this field",
                primary=True,
                foreign=("bindings", "binding_id"),
            ),
            _field(table, "field_id", "string", "Interchange field ID", primary=True),
            _field(table, "owner", "string", "Field owner copied from ownership", enum=OWNERS),
            _field(table, "sync_state", "string", "Stored sync state", enum=SYNC_STATES),
            *_versions(table, "base", "base"),
            *_versions(table, "kn", "KN"),
            *_versions(table, "counterpart", "counterpart"),
        ],
    )


def _plans() -> dict[str, Any]:
    table = "plans"
    return _table(
        table,
        "Exchange plans. idempotency_key resumes the same plan version.",
        [
            _field(table, "plan_id", "string", "Deterministic plan id", primary=True),
            _field(table, "idempotency_key", "string", "Resumable plan key"),
            _field(table, "counterpart_id", "string", "Counterpart instance id"),
            _field(table, "plan_version", "string", "Plan version"),
            _field(table, "status", "string", "Plan status", enum=PLAN_STATUSES),
            _field(table, "created_at", "timestamp", "UTC instant the plan was recorded"),
            _field(table, "contract_version", "string", "Interchange contract version"),
            _field(table, "contract_digest", "string", "Interchange contract digest"),
            _field(table, "rights", "string", "Rights profile of the plan", enum=RIGHTS),
            *_provenance(table),
        ],
        indexes=[_index("plans_idempotency_idx", ("idempotency_key",), unique=True)],
    )


def _operations() -> dict[str, Any]:
    table = "plan_operations"
    return _table(
        table,
        "One field action. The primary key is the resumable operation key.",
        [
            _field(
                table,
                "idempotency_key",
                "string",
                "Resumable operation key",
                primary=True,
            ),
            _field(
                table,
                "plan_id",
                "string",
                "Plan that contains this action",
                foreign=("plans", "plan_id"),
            ),
            _field(
                table,
                "binding_id",
                "string",
                "Binding this action addresses",
                foreign=("bindings", "binding_id"),
            ),
            _field(table, "field_id", "string", "Interchange field ID"),
            _field(
                table, "action", "string", "Create or update. Deletion is absent.", enum=ACTIONS
            ),
            _field(table, "sequence", "integer", "Dependency order within the plan"),
            _field(table, "owner", "string", "Field owner", enum=OWNERS),
            _field(table, "rights", "string", "Rights profile of the action", enum=RIGHTS),
            _field(table, "before_version", "string", "Version before the action"),
            _field(table, "before_hash", "string", "Hash before the action"),
            _field(table, "after_version", "string", "Version the action proposes"),
            _field(table, "after_hash", "string", "Hash the action proposes"),
        ],
        indexes=[
            _index(
                "plan_operations_field_idx",
                ("plan_id", "binding_id", "field_id"),
                unique=True,
            )
        ],
    )


def _approvals() -> dict[str, Any]:
    table = "approvals"
    return _table(
        table,
        "Approval or rejection of one plan, with the approver and provenance.",
        [
            _field(table, "approval_id", "string", "Deterministic approval id", primary=True),
            _field(
                table,
                "plan_id",
                "string",
                "Plan this decision covers",
                foreign=("plans", "plan_id"),
            ),
            _field(table, "decision", "string", "Approval decision", enum=APPROVAL_DECISIONS),
            _field(table, "approver", "string", "Synthetic approver id"),
            _field(table, "approved_at", "timestamp", "UTC instant of the decision"),
            _field(table, "purpose", "string", "Review purpose", enum=PURPOSES),
            _field(table, "target_digest", "string", "Digest of the exact plan content"),
            _field(table, "rights", "string", "Rights profile of the decision", enum=RIGHTS),
            *_provenance(table),
        ],
        indexes=[_index("approvals_plan_idx", ("plan_id",), unique=True)],
    )


def _conflicts() -> dict[str, Any]:
    table = "conflicts"
    return _table(
        table,
        "Recorded conflicts. field_id is binding when the conflict names the whole binding.",
        [
            _field(table, "conflict_id", "string", "Deterministic conflict id", primary=True),
            _field(table, "kind", "string", "Conflict kind", enum=CONFLICT_KINDS),
            _field(
                table,
                "binding_id",
                "string",
                "Binding this conflict cites",
                foreign=("bindings", "binding_id"),
            ),
            _field(
                table,
                "other_binding_id",
                "string",
                "Second binding of a duplicate-binding conflict",
                required=False,
                foreign=("bindings", "binding_id"),
            ),
            _field(table, "field_id", "string", "Interchange field ID, or binding"),
            _field(
                table,
                "kn_id",
                "string",
                "KN ID named by the conflict; null for a parameter template",
                required=False,
            ),
            _field(table, "counterpart_id", "string", "Counterpart instance id"),
            _field(table, "resource", "string", "Counterpart resource name"),
            _field(table, "class_id", "string", "Interchange class id of the bound KN object"),
            _field(table, "counterpart_key", "string", "Counterpart object key"),
            _field(table, "opened_at", "timestamp", "UTC instant the conflict was recorded"),
            _field(
                table, "resolved_at", "timestamp", "UTC instant the conflict closed", required=False
            ),
            _field(
                table,
                "plan_id",
                "string",
                "Plan that recorded the conflict",
                required=False,
                foreign=("plans", "plan_id"),
            ),
            _field(table, "detail_json", "string", "Canonical JSON object with no credentials"),
            _field(table, "rights", "string", "Rights profile of the conflict", enum=RIGHTS),
            *_provenance(table),
        ],
        indexes=[
            _index(
                "conflicts_open_idx",
                ("kind", "counterpart_id", "resource", "counterpart_key", "field_id"),
                unique=True,
                where_null="resolved_at",
            )
        ],
    )


def _optional_versions(table: str, prefix: str, description: str) -> list[dict[str, Any]]:
    return [
        _field(table, f"{prefix}_version", "string", f"{description} version", required=False),
        _field(
            table, f"{prefix}_hash", "string", f"SHA-256 of the {description} value", required=False
        ),
        _field(
            table,
            f"{prefix}_value",
            "string",
            f"Canonical JSON {description} value",
            required=False,
        ),
    ]


def _receipts() -> dict[str, Any]:
    table = "receipts"
    return _table(
        table,
        "Read-back receipts. Columns cover later apply, echo, conflict, loss and verification.",
        [
            _field(table, "receipt_id", "string", "Deterministic receipt id", primary=True),
            _field(
                table,
                "idempotency_key",
                "string",
                "Operation key this receipt closes",
                foreign=("plan_operations", "idempotency_key"),
            ),
            _field(
                table,
                "plan_id",
                "string",
                "Plan the operation belongs to",
                foreign=("plans", "plan_id"),
            ),
            _field(
                table,
                "approval_id",
                "string",
                "Approval that authorized the plan",
                foreign=("approvals", "approval_id"),
            ),
            _field(
                table,
                "binding_id",
                "string",
                "Binding the receipt addresses",
                foreign=("bindings", "binding_id"),
            ),
            _field(
                table,
                "conflict_id",
                "string",
                "Conflict cited by a conflict outcome",
                required=False,
                foreign=("conflicts", "conflict_id"),
            ),
            _field(
                table,
                "kn_id",
                "string",
                "Subject KN ID at receipt time; null for a parameter template",
                required=False,
            ),
            _field(table, "counterpart_id", "string", "Counterpart instance id"),
            _field(table, "resource", "string", "Counterpart resource name"),
            _field(table, "class_id", "string", "Interchange class id of the bound KN object"),
            _field(table, "counterpart_key", "string", "Counterpart object key"),
            _field(table, "field_id", "string", "Interchange field ID"),
            _field(table, "owner", "string", "Field owner", enum=OWNERS),
            _field(table, "action", "string", "Planned action", enum=ACTIONS),
            _field(table, "outcome", "string", "Receipt outcome", enum=RECEIPT_OUTCOMES),
            _field(
                table,
                "sync_state",
                "string",
                "Sync state copied onto the receipt",
                enum=SYNC_STATES,
            ),
            _field(table, "binding_version", "string", "Binding generation at receipt time"),
            *_versions(table, "base", "base"),
            *_versions(table, "kn", "KN"),
            *_versions(table, "counterpart", "counterpart"),
            *_optional_versions(table, "written", "written"),
            *_optional_versions(table, "read_back", "read-back"),
            _field(table, "recorded_at", "timestamp", "UTC instant the receipt was recorded"),
            _field(table, "rights", "string", "Rights profile of the receipt", enum=RIGHTS),
            _field(table, "contract_version", "string", "Interchange contract version"),
            _field(table, "contract_digest", "string", "Interchange contract digest"),
            *_provenance(table),
            _field(
                table, "verification_ref", "string", "Digest of a referenced review", required=False
            ),
            _field(
                table,
                "verification_purpose",
                "string",
                "Purpose of the referenced review",
                required=False,
                enum=PURPOSES,
            ),
            _field(
                table,
                "verification_attribution",
                "string",
                "Whether the reference is local or external",
                required=False,
                enum=ATTRIBUTIONS,
            ),
            _field(
                table,
                "loss_kind",
                "string",
                "Loss kind when the field could not be carried",
                required=False,
                enum=LOSS_KINDS,
            ),
        ],
        indexes=[_index("receipts_key_idx", ("idempotency_key",), unique=True)],
        presence=[
            _presence("written_record", ("written_version", "written_hash", "written_value")),
            _presence(
                "read_back_record", ("read_back_version", "read_back_hash", "read_back_value")
            ),
            _presence(
                "verification_ref",
                ("verification_ref", "verification_purpose", "verification_attribution"),
            ),
        ],
    )
