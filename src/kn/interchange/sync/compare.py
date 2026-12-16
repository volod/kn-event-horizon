"""Three-way sync actions and echo suppression.

The sync state compares canonical JSON. A counterpart value that `echoes` the last value KN
wrote, in the counterpart's own representation, is an echo: it confirms the binding and creates
no claim. Rank order is the evidence update-policy order.
A higher rank has the lower index. Equal ranks do not win, so a KN-owned field opens a review
instead of being overwritten.
"""

from kn.evidence.policy import RANK_ORDER
from kn.interchange.ledger.keys import value_hash, value_text
from kn.interchange.ledger.model import ValueHash
from kn.interchange.sync.echo import echoes
from kn.interchange.sync.model import (
    ACTION_CLAIM,
    ACTION_NONE,
    ACTION_REVIEW,
    ACTION_UPDATE,
    Claim,
    Decision,
    FieldView,
)


def snapshot(version: str, value: object) -> ValueHash:
    """One comparison version. The digest is the SHA-256 of the canonical JSON text."""
    text = value_text(value)
    return ValueHash(version, value_hash(text), text)


def versions(
    base: object, kn: object, counterpart: object
) -> tuple[ValueHash, ValueHash, ValueHash]:
    """Base, KN and counterpart versions. Equal texts share one version."""
    base_hash = snapshot("1", base)
    kn_hash = base_hash if value_text(kn) == base_hash.value else snapshot("2", kn)
    counterpart_text = value_text(counterpart)
    if counterpart_text == base_hash.value:
        return base_hash, kn_hash, base_hash
    if counterpart_text == kn_hash.value:
        return base_hash, kn_hash, kn_hash
    return base_hash, kn_hash, snapshot("3", counterpart)


def comparison_state(base: str, kn: str, counterpart: str) -> str:
    """The sync state of three canonical values. Agreeing currents are `in_sync`."""
    if kn == counterpart:
        return "in_sync"
    if counterpart == base:
        return "kn_changed"
    if kn == base:
        return "counterpart_changed"
    return "both_changed"


def decide(view: FieldView) -> Decision:
    """The action, claim and write bit for one field."""
    _check(view)
    state = comparison_state(
        value_text(view.base), value_text(view.kn), value_text(view.counterpart)
    )
    if state == "in_sync":
        return Decision(state, ACTION_NONE, None, False, False)
    if state == "kn_changed":
        write = view.owner == "kn"
        action = ACTION_UPDATE if write else ACTION_NONE
        return Decision(state, action, None, False, write)
    return _import(view, state)


def _import(view: FieldView, state: str) -> Decision:
    if view.last_write is not None and echoes(
        view.last_write,
        view.counterpart,
        value_kind=view.value_kind,
        unit=view.unit,
        scale=view.scale,
    ):
        return Decision(state, ACTION_NONE, None, True, False)
    claim = Claim(view.field_id, value_text(view.counterpart), view.claim_rank)
    loses = _rank(view.claim_rank) >= _rank(view.kn_rank)
    if loses and view.owner == "kn":
        return Decision(state, ACTION_REVIEW, claim, False, False)
    return Decision(state, ACTION_CLAIM, claim, False, False)


def _check(view: FieldView) -> None:
    if view.owner not in {"kn", "counterpart"}:
        raise ValueError("use kn or counterpart as the owner")
    _rank(view.claim_rank)
    _rank(view.kn_rank)


def _rank(value: str) -> int:
    if value not in RANK_ORDER:
        raise ValueError("use a source rank")
    return RANK_ORDER.index(value)
