"""Invalid references, missing reasons, versions and stamps fail without echoing values."""

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import parse_json
from kn.interchange import InterchangeError, load, validate
from tests.interchange.builders import (
    OTHER_PART,
    PART,
    SPLIT_LEFT,
    SUCCESSOR,
    examples,
    stated,
)

ROOT = Path(__file__).resolve().parents[2]
Mutator = Callable[[dict[str, Any]], None]


def test_duplicate_json_keys_fail_before_validation() -> None:
    with pytest.raises(ContractError, match="duplicate") as caught:
        parse_json('{"kn_id": "a", "kn_id": "b"}')
    assert "kn_id" not in caught.value.hint


def _assert_rejected(name: str, schema: str, mutate: Mutator, rule: str, hidden: str) -> None:
    contract = load(ROOT)
    document = copy.deepcopy(examples(contract)[name][1])
    mutate(document)
    with pytest.raises(InterchangeError) as caught:
        validate(document, schema, contract)
    assert any(item.rule == rule for item in caught.value.diagnostics)
    assert isinstance(caught.value, ContractError)
    if hidden:
        assert hidden not in str(caught.value)
        assert all(hidden not in item.hint for item in caught.value.diagnostics)


def _field(document: dict[str, Any], field_id: str) -> dict[str, Any]:
    return next(item for item in document["fields"] if item["field_id"] == field_id)


def _unknown(document: dict[str, Any]) -> None:
    _field(document, "part.package_code")["field_id"] = "part.not_a_field"


def _both(document: dict[str, Any]) -> None:
    _field(document, "part.package_code")["missing_reason"] = "not_found"


def _neither(document: dict[str, Any]) -> None:
    del _field(document, "part.package_code")["value"]


def _emptied(document: dict[str, Any]) -> None:
    _field(document, "physical.weight")["missing_reason"] = "not_found"


def _source_empty(document: dict[str, Any]) -> None:
    field = _field(document, "part.package_code")
    del field["value"]
    field["missing_reason"] = "source_empty"


def _version(document: dict[str, Any]) -> None:
    document["contract_version"] = "9.9.9"


def _partial_stamp(document: dict[str, Any]) -> None:
    del document["verification"]["human_verified_by"]


def _null_stamp(document: dict[str, Any]) -> None:
    document["verification"]["human_verified_at"] = None


def _record_field(document: dict[str, Any]) -> None:
    document["verification"]["field_id"] = "lifecycle.status"


def _field_scope(document: dict[str, Any]) -> None:
    _field(document, "lifecycle.status")["verification"]["field_id"] = "physical.length"


def _active_redirect(document: dict[str, Any]) -> None:
    document["lifecycle"]["redirects"] = [SUCCESSOR]


def _self_redirect(document: dict[str, Any]) -> None:
    document["lifecycle"]["state"] = "merged"
    document["lifecycle"]["redirects"] = [PART]


def _bad_kn(document: dict[str, Any]) -> None:
    document["kn_id"] = "kn:not-a-uuid"


def _blocking(document: dict[str, Any]) -> None:
    document["identity_attributes"] = [
        item for item in document["identity_attributes"] if item["field_id"] == "part.mpn"
    ]


def _credential(document: dict[str, Any]) -> None:
    uri = "https://user:secret@example.invalid/parts/lm358"
    _field(document, "part.package_code")["provenance"]["origin_uri"] = uri


def _removed(document: dict[str, Any]) -> None:
    _field(document, "part.package_code")["change"] = "removed"


def _month(document: dict[str, Any]) -> None:
    _field(document, "part.package_code")["provenance"]["fetched_at"] = "2026-13-01T00:00:00Z"


def _unit(document: dict[str, Any]) -> None:
    del _field(document, "physical.length")["unit"]


def _stated_not(document: dict[str, Any]) -> None:
    _field(document, "physical.height")["value"] = "0.001"


def _wrong_class(document: dict[str, Any]) -> None:
    document["fields"].append(stated("physical.length", "added", value="0.0049", unit="m"))


def _merged_empty(document: dict[str, Any]) -> None:
    document["lifecycle"]["redirects"] = []


def _split_one(document: dict[str, Any]) -> None:
    document["lifecycle"]["redirects"] = [SPLIT_LEFT]


def _self_relation(document: dict[str, Any]) -> None:
    document["target_kn_id"] = document["source_kn_id"]


def _unsorted(document: dict[str, Any]) -> None:
    document["files"][0], document["files"][1] = document["files"][1], document["files"][0]


def _hostile(document: dict[str, Any]) -> None:
    document["files"][0]["path"] = "classes/../../etc/passwd"


def _full_mark(document: dict[str, Any]) -> None:
    document["watermark"] = "2026-01-01T00:00:00Z"


def _delta_null(document: dict[str, Any]) -> None:
    document["watermark"] = None


PART_DOC = "object-manufacturer-part.json"
OBJECT = "object_record"
CASES = [
    (PART_DOC, OBJECT, _unknown, "reference", "part.not_a_field"),
    ("object-organization.json", OBJECT, _wrong_class, "reference", "0.0049"),
    (PART_DOC, OBJECT, _both, "missing_reason", "not_found"),
    (PART_DOC, OBJECT, _neither, "missing_reason", ""),
    (PART_DOC, OBJECT, _emptied, "missing_reason", "not_found"),
    (PART_DOC, OBJECT, _source_empty, "missing_reason", ""),
    (PART_DOC, OBJECT, _version, "version", "9.9.9"),
    (PART_DOC, OBJECT, _partial_stamp, "verification", ""),
    (PART_DOC, OBJECT, _null_stamp, "verification", ""),
    (PART_DOC, OBJECT, _record_field, "verification", ""),
    (PART_DOC, OBJECT, _field_scope, "verification", "physical.length"),
    (PART_DOC, OBJECT, _active_redirect, "lifecycle", SUCCESSOR),
    (PART_DOC, OBJECT, _self_redirect, "lifecycle", PART),
    (PART_DOC, OBJECT, _bad_kn, "reference", "not-a-uuid"),
    (PART_DOC, OBJECT, _blocking, "reference", ""),
    (PART_DOC, OBJECT, _credential, "provenance", "secret"),
    (PART_DOC, OBJECT, _removed, "schema", "removed"),
    (PART_DOC, OBJECT, _month, "provenance", "2026-13"),
    (PART_DOC, OBJECT, _unit, "unit", ""),
    (PART_DOC, OBJECT, _stated_not, "change", "0.001"),
    ("object-product-family.json", OBJECT, _merged_empty, "lifecycle", ""),
    ("object-product-model.json", OBJECT, _split_one, "lifecycle", SPLIT_LEFT),
    ("relation-substitute.json", "relation_record", _self_relation, "reference", OTHER_PART),
    ("manifest-full.json", "package_manifest", _unsorted, "manifest", ""),
    ("manifest-full.json", "package_manifest", _hostile, "manifest", "passwd"),
    ("manifest-full.json", "package_manifest", _full_mark, "manifest", ""),
    ("manifest-delta.json", "package_manifest", _delta_null, "manifest", ""),
]


@pytest.mark.parametrize(("name", "schema", "mutate", "rule", "hidden"), CASES)
def test_case(name: str, schema: str, mutate: Mutator, rule: str, hidden: str) -> None:
    _assert_rejected(name, schema, mutate, rule, hidden)
