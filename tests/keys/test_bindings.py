"""Each recipe member names one stored or logical field that can hold it."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from kn.contracts.diagnostics import ContractError
from kn.contracts.key_bindings import binding_problems, check_bindings
from kn.contracts.registry import registered_contracts
from kn.keys.kinds import RECIPES
from kn.keys.recipe import DIGEST, KN_ID, Recipe, key, member, optional

CLAIMS = "kn.core.evidence/claims"
type Change = Callable[[Recipe], Recipe]


def _recipe(label: str) -> Recipe:
    return next(item for item in RECIPES if item.label == label)


def _with(*members: object) -> Change:
    return lambda item: replace(item, members=(*item.members, *members))  # type: ignore[arg-type]


def test_every_registered_recipe_is_bound_to_the_registered_contracts() -> None:
    assert list(binding_problems(registered_contracts())) == []


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (_with(member("extra", "evidence.claims.no_such_field")), "neither a stored nor a logical"),
        (_with(member("extra", "evidence.aliases.normalizer")), f"is not a field of {CLAIMS}"),
        (_with(optional("extra", "evidence.claims.recorded_at")), "state the presence"),
        (_with(member("extra", "evidence.claims.source_id", DIGEST)), "another type, role or kind"),
        (_with(member("extra", "evidence.claims.evidence_id", key("claim"))), "another type"),
        (_with(member("extra", "evidence.claims.record_id", KN_ID)), "another type, role or kind"),
        (lambda item: replace(item, table="kn.core.evidence/aliases"), "no column of"),
    ],
)
def test_a_wrong_binding_is_named(change: Change, problem: str) -> None:
    changed = [change(item) if item.label == "claim" else item for item in RECIPES]
    found = list(binding_problems(registered_contracts(), changed))
    assert any(problem in item for item in found), found
    with pytest.raises(ContractError, match="binding"):
        check_bindings(registered_contracts(), changed)


def test_the_claim_recipe_covers_what_a_claim_states() -> None:
    names = {item.name for item in _recipe("claim").members}
    assert {"subject", "field", "evidence"} <= names
    assert "recorded_at" not in names
