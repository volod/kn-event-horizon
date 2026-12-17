"""Redirect one binding when two bound objects merge, and record the duplicate.

Both bindings are of one counterpart resource. Objects bound to several resources need one merge
for each resource where both are bound.
"""

from dataclasses import replace
from datetime import datetime

from kn.contracts.model import canonical
from kn.interchange.ledger.model import OBJECT_FIELD, Binding, Conflict, Provenance
from kn.interchange.sync.errors import refuse

_MERGED = canonical({"reason": "merged"})


def merged(
    left: Binding,
    right: Binding,
    survivor: str,
    at: datetime,
    provenance: Provenance,
) -> tuple[Binding, Conflict]:
    """One redirected binding and one duplicate-binding conflict. No counterpart write."""
    _pair(left, right, survivor)
    kept, loser = (left, right) if left.kn_id == survivor else (right, left)
    redirected = replace(
        loser,
        status="redirected",
        redirect_state="redirect",
        redirect_kn_id=survivor,
        ended_at=at,
    )
    conflict = Conflict(
        kind="duplicate_binding",
        counterpart_id=kept.counterpart_id,
        resource=kept.resource,
        class_id=kept.class_id,
        counterpart_key=kept.counterpart_key,
        field_id=OBJECT_FIELD,
        kn_id=kept.kn_id,
        binding_version=kept.binding_version,
        other_counterpart_key=redirected.counterpart_key,
        other_binding_version=redirected.binding_version,
        opened_at=at,
        resolved_at=None,
        plan_version=None,
        detail=_MERGED,
        rights=kept.rights,
        provenance=provenance,
    )
    return redirected, conflict


def _pair(left: Binding, right: Binding, survivor: str) -> None:
    same_pair = (
        left.counterpart_id == right.counterpart_id
        and left.resource == right.resource
        and left.class_id == right.class_id
        and left.counterpart_key != right.counterpart_key
        and left.kn_id != right.kn_id
    )
    active = _active(left) and _active(right)
    if not same_pair or not active or survivor not in {left.kn_id, right.kn_id}:
        raise refuse("duplicate_binding", "redirect one merged binding")


def _active(binding: Binding) -> bool:
    return (
        binding.status == "active"
        and binding.redirect_state == "none"
        and binding.redirect_kn_id is None
        and binding.ended_at is None
    )
