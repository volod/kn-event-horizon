"""A key inside a JSON column is declared where the model that writes the document has it."""

from collections.abc import Iterator
from typing import Any

import pytest
from pydantic import TypeAdapter

from kn.contracts.physical import extensions
from kn.contracts.registry import registered_contracts
from kn.evidence.reviews import ReviewDecision
from kn.identity.events import Event
from kn.identity.model import Candidate, FieldChange, FieldHash
from kn.keys.forms import DIGEST_ROLES, KIND_ROLES, KeyForm
from kn.review.model import Decision

MODELS: dict[str, Any] = {
    "evidence.human_verification_decisions.event_json": Decision,
    "evidence.review_decisions.event_json": ReviewDecision,
    "identity.lifecycle_events.event_json": Event,
    "identity.matches.candidates_json": tuple[Candidate, ...],
    "identity.change_sets.changes_json": tuple[FieldChange, ...],
    "identity.source_versions.field_hashes_json": tuple[FieldHash, ...],
}
# Text that names no record, by its full path: reasons, and the names of rules and their versions.
# The review observation and profile are whole JSON documents, which no path can reach into.
PROSE = {
    "evidence.human_verification_decisions.event_json": {
        "/queue/kind",
        "/queue/record/reason_code",
        "/reason",
    },
    "evidence.review_decisions.event_json": {"/reason"},
    "identity.lifecycle_events.event_json": {
        "/payload/blanks/citation/origin_uri",
        "/payload/blanks/fields/*/locator",
        "/payload/blanks/fields/*/original_unit",
        "/payload/blanks/fields/*/original_value",
        "/payload/blanks/origin_uri",
        "/payload/blanks/rights",
        "/payload/candidates/*/features/*/comparator",
        "/payload/candidates/*/features/*/outcome",
        "/payload/normalizer",
        "/payload/profile_version",
        "/payload/review_observation",
        "/payload/review_profile",
        "/reason",
    },
    "identity.matches.candidates_json": {"/*/features/*/comparator", "/*/features/*/outcome"},
}
type Node = dict[str, Any]


def _declared() -> dict[str, list[Node]]:
    return {
        field.field_id: nested
        for contract in registered_contracts()
        for table in contract.tables
        for field in table.fields
        if (nested := extensions(field).get("nestedKeys"))
    }


def _variants(node: Node, root: Node) -> Iterator[Node]:
    """The node behind references and unions."""
    if "$ref" in node:
        yield from _variants(root["$defs"][node["$ref"].rpartition("/")[2]], root)
        return
    nested = [item for name in ("anyOf", "oneOf", "allOf") for item in node.get(name, [])]
    if not nested:
        yield node
    for item in nested:
        yield from _variants(item, root)


def _step(node: Node, part: str) -> list[Node]:
    if part == "*":
        return [node["items"]] if "items" in node else []
    return [child for name, child in node.get("properties", {}).items() if name == part]


def _at(path: str, root: Node) -> list[Node]:
    nodes = list(_variants(root, root))
    for part in path.split("/")[1:]:
        found = [child for node in nodes for child in _step(node, part)]
        nodes = [item for node in found for item in _variants(node, root)]
    return [node for node in nodes if node.get("type") == "string"]


def _forms(declared: Node) -> tuple[str, ...]:
    return KeyForm(declared["role"], tuple(declared.get("kinds", ()))).patterns


def _forms_at(declared: list[Node], path: str) -> set[str] | None:
    """A queue candidate is a key, a KN ID or an event, so its model holds text: no form."""
    same = [item for item in declared if item["path"] == path]
    if not {item["role"] for item in same} <= DIGEST_ROLES | KIND_ROLES:
        return None
    return {form for item in same for form in _forms(item)}


@pytest.mark.parametrize("field_id", MODELS)
def test_a_declared_path_leads_to_a_key_of_the_writing_model(field_id: str) -> None:
    root = TypeAdapter(MODELS[field_id]).json_schema()
    declared = _declared()[field_id]
    for item in declared:
        nodes = _at(item["path"], root)
        assert nodes, item["path"]
        forms = _forms_at(declared, item["path"])
        assert forms is None or {node.get("pattern") for node in nodes} == forms, item["path"]


def _texts(node: Node, root: Node, path: str = "") -> Iterator[str]:
    """Every path whose value is free text or a key; value lists and instants name nothing."""
    for item in _variants(node, root):
        plain = item.keys().isdisjoint({"enum", "const"}) and item.get("format") != "date-time"
        if item.get("type") == "string" and plain:
            yield path
        for name, child in item.get("properties", {}).items():
            yield from _texts(child, root, f"{path}/{name}")
        if "items" in item:
            yield from _texts(item["items"], root, f"{path}/*")


@pytest.mark.parametrize("field_id", MODELS)
def test_every_text_of_the_writing_model_is_a_declared_key_or_reviewed_prose(field_id: str) -> None:
    root = TypeAdapter(MODELS[field_id]).json_schema()
    declared = {item["path"] for item in _declared()[field_id]}
    assert set(_texts(root, root)) - declared == PROSE.get(field_id, set())


def test_every_document_with_keys_is_covered() -> None:
    exchange = {name for name in _declared() if name.startswith("interchange.")}
    others = {"evidence.review_items.candidates_json"} | exchange
    assert _declared().keys() == MODELS.keys() | others
