"""Kinds of the exchange ledger.

`xplan` and `xoperation` are operation keys: they cover the natural identity of a plan and of one
field action, never the payload, so a retry resumes and a corrected payload keeps its key.
"""

from typing import Final

from kn_ontology.contracts.key_registry import Member

from kn.keys.recipe import DIGEST, INSTANT, Recipe, key, member, optional

_CONTRACT: Final = "kn.core.interchange"


def _recipe(code: int, label: str, table: str, meaning: str, *members: Member) -> Recipe:
    return Recipe(code, label, meaning, members, table=f"{_CONTRACT}/{table}")


KINDS: Final = (
    _recipe(
        0x240,
        "xbinding",
        "bindings",
        "One generation of a binding between a KN object and a counterpart object.",
        member("counterpart", "interchange.bindings.counterpart_id"),
        member("resource", "interchange.bindings.resource"),
        member("counterpart_key", "interchange.bindings.counterpart_key"),
        member("version", "interchange.bindings.binding_version"),
    ),
    _recipe(
        0x241,
        "xplan",
        "plans",
        "One plan version for one counterpart.",
        member("counterpart", "interchange.plans.counterpart_id"),
        member("version", "interchange.plans.plan_version"),
    ),
    _recipe(
        0x242,
        "xoperation",
        "plan_operations",
        "One field action of one plan on one binding, across retries.",
        member("plan", "interchange.plan_operations.plan_id", key("xplan")),
        member("binding", "interchange.plan_operations.binding_id", key("xbinding")),
        member("field", "interchange.plan_operations.field_id"),
        member("action", "interchange.plan_operations.action"),
    ),
    _recipe(
        0x243,
        "xapproval",
        "approvals",
        "One decision of one approver about the exact content of a plan.",
        member("plan", "interchange.approvals.plan_id", key("xplan")),
        member("decision", "interchange.approvals.decision"),
        member("approver", "interchange.approvals.approver"),
        member("approved_at", "interchange.approvals.approved_at", INSTANT),
        member("target_sha256", "interchange.approvals.target_digest", DIGEST),
    ),
    _recipe(
        0x244,
        "xconflict",
        "conflicts",
        "One opening of a conflict on one counterpart field.",
        member("conflict_kind", "interchange.conflicts.kind"),
        member("counterpart", "interchange.conflicts.counterpart_id"),
        member("resource", "interchange.conflicts.resource"),
        member("counterpart_key", "interchange.conflicts.counterpart_key"),
        member("field", "interchange.conflicts.field_id"),
        member("opened_at", "interchange.conflicts.opened_at", INSTANT),
    ),
    _recipe(
        0x245,
        "xreceipt",
        "receipts",
        "One recorded outcome of one operation.",
        member("operation", "interchange.receipts.idempotency_key", key("xoperation")),
        member("outcome", "interchange.receipts.outcome"),
        member("recorded_at", "interchange.receipts.recorded_at", INSTANT),
    ),
    Recipe(
        0x246,
        "xobject",
        "One counterpart object or observation series, cited where no claim exists yet.",
        (
            member("counterpart", "interchange.bindings.counterpart_id"),
            member("resource", "interchange.bindings.resource"),
            member("counterpart_key", "interchange.bindings.counterpart_key"),
            member("series", "interchange.bindings.series"),
        ),
    ),
    Recipe(
        0x247,
        "xcandidate",
        "One counterpart value that an exchange conflict puts before a reviewer against KN's value.",
        (
            member("counterpart", "interchange.conflicts.counterpart_id"),
            member("field", "interchange.conflicts.field_id"),
            member("resource", "interchange.conflicts.resource"),
            member("counterpart_key", "interchange.conflicts.counterpart_key"),
            member("series", "interchange.bindings.series"),
            member("kn_value_sha256", "interchange.field_sync.kn_hash", DIGEST),
            member("counterpart_value_sha256", "interchange.field_sync.counterpart_hash", DIGEST),
            # The same edit made again after a later write of KN is another question.
            optional("last_receipt", "interchange.receipts.receipt_id", key("xreceipt")),
        ),
    ),
)
