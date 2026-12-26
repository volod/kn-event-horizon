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


def test_loading_the_reviewed_registry_checks_the_bindings(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(contracts: object) -> None:
        raise ContractError((), "binding", "planted")

    monkeypatch.setattr("kn.contracts.registry.check_bindings", refuse)
    with pytest.raises(ContractError, match="planted"):
        registered_contracts()


def test_every_member_of_one_recipe_names_another_field() -> None:
    for item in RECIPES:
        fields = [part.field_id for part in item.members]
        names = [part.name for part in item.members]
        assert len(set(fields)) == len(fields), item.label
        assert len(set(names)) == len(names), item.label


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


def test_an_unused_logical_field_is_named() -> None:
    kept = [item for item in RECIPES if item.label != "booksource"]
    assert list(binding_problems(registered_contracts(), kept)) == [
        "books.source.source_sha256: no recipe uses it"
    ]


def test_a_field_that_leaves_its_contract_is_named() -> None:
    contracts = list(registered_contracts())
    index = next(n for n, item in enumerate(contracts) if item.contract_id == "kn.core.evidence")
    table = next(item for item in contracts[index].tables if item.name == "claims")
    fields = tuple(field for field in table.fields if field.name != "field_id")
    tables = tuple(
        replace(item, fields=fields) if item.name == "claims" else item
        for item in contracts[index].tables
    )
    contracts[index] = replace(contracts[index], tables=tables)
    assert list(binding_problems(contracts)) == [
        "claim.field: evidence.claims.field_id is neither a stored nor a logical field"
    ]


def test_the_claim_recipe_covers_what_a_claim_states() -> None:
    names = {item.name for item in _recipe("claim").members}
    assert {"subject", "field", "evidence"} <= names
    assert "recorded_at" not in names
