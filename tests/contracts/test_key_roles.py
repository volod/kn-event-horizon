"""Every key, digest and identifier column states its role, kind and target, or lint names it."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from kn.contracts.diagnostics import ContractError
from tests.contracts.key_fixture import (
    claims,
    column,
    content,
    document,
    evidence,
    load,
    reference,
)

OPAQUE = {"role": "opaque_id", "unlinked": "other_contract"}


def refusal(tmp_path: Path, extra: dict[str, Any]) -> str:
    """The message that the claim table gives with one more column."""
    data = document(evidence_records=evidence(), claims=[*claims(), extra])
    with pytest.raises(ContractError) as error:
        load(tmp_path, data)
    return str(error.value)


def test_a_contract_with_every_role_declared_loads(tmp_path: Path) -> None:
    contract = load(tmp_path, document())
    assert [table.name for table in contract.tables] == ["evidence_records", "claims"]


@pytest.mark.parametrize("described", ["SHA-256 of the claim and its source", "A 64-hex claim key"])
def test_a_native_key_is_not_described_as_a_digest(tmp_path: Path, described: str) -> None:
    """The description reaches the documents and models of every engine."""
    declared = content("claim", unlinked="other_producer")
    key = column("cited", description=described, key=declared, physical="uuid")
    assert "cited: describe the key" in refusal(tmp_path, key)


@pytest.mark.parametrize(
    "undeclared",
    [
        column("record_id"),
        column("request_keys"),
        column("content_sha256"),
        column("checksum"),
        column("token", description="SHA-256 of the body"),
        column("subject", description="KN ID of the subject"),
        column("holder", physical="uuid"),
        column("mpn"),
        column("supplier_sku"),
        column("gtin"),
        column("evidence"),
        column("reviewer"),
        column("review_reference"),
        column("resource"),
        column("part", primary=True),
        column("owner", foreignKey=reference("claims", "owner", "claim_key")),
    ],
    ids=lambda item: item["name"],
)
def test_a_column_that_identifies_something_needs_a_role(
    tmp_path: Path, undeclared: dict[str, Any]
) -> None:
    message = refusal(tmp_path, undeclared)
    assert f": role: {undeclared['name']}: declare kn.key" in message


@pytest.mark.parametrize(
    "plain",
    [
        column("title", description="Name that the publisher gives"),
        column("identity_note"),
        column("state_id", enum=["open", "closed"]),
        column("record_count_id", logical="integer"),
        column("details_json", nestedKeys=[]),
    ],
    ids=lambda item: item["name"],
)
def test_a_column_that_identifies_nothing_needs_no_role(
    tmp_path: Path, plain: dict[str, Any]
) -> None:
    load(tmp_path, document(evidence_records=evidence(), claims=[*claims(), plain]))


@pytest.mark.parametrize(
    ("wrong", "rule"),
    [
        (column("other_key", {"role": "content_key"}), "kind"),
        (column("other_key", content("invented")), "kind"),
        (column("other_key", {**OPAQUE, "kinds": ["claim"]}), "kind"),
        (column("details_json"), "nestedKeys"),
        (column("details", description="Canonical JSON of the details"), "nestedKeys"),
        (column("parent_key", content("claim")), "reference"),
        (column("subject_id", {"role": "opaque_id"}), "reference"),
        (column("event_id", {"role": "event_identity"}), "reference"),
        (column("parent_key", content("claim", unlinked="other_contract")), "reference"),
        (column("parent_key", content("claim", unlinked="unstored")), "reference"),
        (column("source_id", {"role": "logical_id", "unlinked": "projection"}), "reference"),
        (column("item_key", content("setitem", unlinked="unstored", repeats=True)), "unique"),
        (column("holder_id", OPAQUE, physical="bytea"), "physicalType"),
        (column("body_sha256", {"role": "version_digest"}, physical="uuid"), "physicalType"),
        (column("native_id", {"role": "native_id"}, physical="uuid"), "physicalType"),
        (column("count_id", {"role": "native_id"}, logical="integer"), "role"),
    ],
)
def test_a_declaration_that_contradicts_its_column_is_refused(
    tmp_path: Path, wrong: dict[str, Any], rule: str
) -> None:
    assert f": {rule}: " in refusal(tmp_path, wrong)


def test_a_name_that_is_not_an_identifier_stays_out_of_the_message(tmp_path: Path) -> None:
    assert "leaked" not in refusal(tmp_path, column("leaked secret id"))


def test_a_key_of_the_own_kind_beside_the_primary_key_is_a_reference(tmp_path: Path) -> None:
    """A row that names another row of its table needs a foreign key to that table."""
    message = refusal(tmp_path, column("replaces_key", content("claim")))
    assert ": reference: replaces_key: add kn.foreignKey" in message


@pytest.mark.parametrize(
    ("nested", "rule"),
    [
        ([{"path": "/a", **content("invented")}], "kind"),
        ([{"path": "/a", "role": "content_key"}], "kind"),
        ([{"path": "/a", "role": "opaque_id", "kinds": ["claim"]}], "kind"),
        ([{"path": "/a", **content("claim")}, {"path": "/b", "role": "operation_key"}], "kind"),
    ],
)
def test_a_nested_key_states_registered_kinds_like_a_column(
    tmp_path: Path, nested: list[dict[str, Any]], rule: str
) -> None:
    message = refusal(tmp_path, column("details_json", nestedKeys=nested))
    assert f": {rule}: details_json: " in message


def test_only_a_text_column_holds_nested_keys(tmp_path: Path) -> None:
    message = refusal(tmp_path, column("details", logical="integer", nestedKeys=[]))
    assert ": nestedKeys: details: " in message


def test_the_whole_document_may_be_one_key(tmp_path: Path) -> None:
    whole = column("details_json", nestedKeys=[{"path": "", "role": "opaque_id"}])
    load(tmp_path, document(evidence_records=evidence(), claims=[*claims(), whole]))


def test_a_document_column_cannot_also_be_a_key(tmp_path: Path) -> None:
    message = refusal(tmp_path, column("body_id", {"role": "native_id"}, nestedKeys=[]))
    assert ": nestedKeys: " in message


def _other_kind(target: dict[str, Any]) -> None:
    target["value"] = content("claim", "evidence")


def _other_role(target: dict[str, Any]) -> None:
    target["value"] = {"role": "opaque_id"}


@pytest.mark.parametrize("change", [_other_kind, _other_role])
def test_a_foreign_key_accepts_only_what_its_target_holds(
    tmp_path: Path, change: Callable[[dict[str, Any]], None]
) -> None:
    data = document()
    link = data["schema"][1]["properties"][1]
    change(next(item for item in link["customProperties"] if item["property"] == "kn.key"))
    with pytest.raises(ContractError, match="role, kinds and form of the target"):
        load(tmp_path, data)


def test_a_foreign_key_has_the_physical_type_of_its_target(tmp_path: Path) -> None:
    data = document()
    del data["schema"][1]["properties"][1]["physicalType"]
    with pytest.raises(ContractError, match="role, kinds and form of the target"):
        load(tmp_path, data)


def test_a_partial_index_does_not_make_a_shared_key_unique(tmp_path: Path) -> None:
    """Several closed rows share the key, so only `repeats` describes the column."""
    data = document(
        canonical_facts=[
            column("fact_version_id", content("factversion"), primary=True),
            column("fact_key", content("fact", repeats=True), required=True),
            column("closed_at", logical="timestamp"),
        ]
    )
    index = {
        "name": "facts_current_idx",
        "fields": ["fact_key"],
        "method": "btree",
        "unique": True,
        "whereNull": "closed_at",
    }
    data["schema"][0]["customProperties"] = [{"property": "kn.index", "value": [index]}]
    load(tmp_path, data)
    del index["whereNull"]
    with pytest.raises(ContractError, match="rows share"):
        load(tmp_path, data)
