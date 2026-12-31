"""Generated native models and physical templates handle edge cases without coercion."""

import json
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kn.contracts import load_contract
from kn.contracts.compiler import compile_contract
from kn.contracts.diagnostics import ContractError
from kn.contracts.exports import artifacts
from kn.contracts.registry import registered_contracts
from kn.domains.space.satcom import SATCOM_CONTRACT
from kn.evidence.contract import evidence_contract
from tests.contracts.test_compiler import compiler_document, write_document
from tests.instants import LIMITS, OUTSIDE
from tests.sample_keys import sample_text


def test_native_models_preserve_exact_types_and_reject_lossy_values() -> None:
    namespace: dict = {}
    contract = load_contract(SATCOM_CONTRACT)
    exec(compile(artifacts(contract)["pydantic/models.py"], "models.py", "exec"), namespace)
    model = namespace["EvidenceClaims"]
    values = {
        field.name: sample_text(field)
        for field in contract.table("evidence_claims").fields
        if field.required
    }
    values.update(
        qualifier="exact",
        verification_status="quote_verified",
        information_character="manufacturer_operator_statement",
    )
    values.update(
        is_canonical=False,
        value_num=Decimal("0.704"),
        access_date=date(2026, 11, 22),
        fact_date="2026-11",
    )
    record = model(**values)
    assert record.value_num == Decimal("0.704")
    assert json.loads(record.model_dump_json())["value_num"] == "0.704"
    for invalid in [float("nan"), 0.704, Decimal("1e40"), Decimal("0.0000000000000000001")]:
        with pytest.raises(ValidationError):
            model(**{**values, "value_num": invalid})
    with pytest.raises(ValidationError):
        model(**{**values, "fact_date": "November"})


def _generated(contract_id: str, model: str) -> Any:
    contract = next(item for item in registered_contracts() if item.contract_id == contract_id)
    namespace: dict[str, Any] = {}
    exec(compile(artifacts(contract)["pydantic/models.py"], "models.py", "exec"), namespace)
    return namespace[model]


def _generated_times(value: str) -> list[Callable[[], Any]]:
    """The ways a row model reads a time: native and JSON, for a required and an optional field."""
    alias = _generated("kn.core.evidence", "Aliases")
    record = {
        field.name: sample_text(field)
        for field in evidence_contract().table("aliases").fields
        if field.required and field.name != "recorded_at"
    }
    tag = _generated("kn.core.semantic", "EntityTags")
    model = json.loads((Path(__file__).parents[1] / "semantic/fixtures/model.json").read_text())
    row = {**model["entity_tags"][0], "valid_from": None}
    native = datetime.fromisoformat(value)
    return [
        lambda: alias(**{**record, "recorded_at": native}).recorded_at,
        lambda: alias.model_validate_json(json.dumps({**record, "recorded_at": value})).recorded_at,
        lambda: tag(**{**row, "valid_to": native}).valid_to,
        lambda: tag.model_validate_json(json.dumps({**row, "valid_to": value})).valid_to,
    ]


@pytest.mark.parametrize("value", OUTSIDE)
def test_row_models_refuse_a_time_outside_the_calendar(value: str) -> None:
    for read in _generated_times(value):
        with pytest.raises(ValidationError, match="outside the calendar"):
            read()


@pytest.mark.parametrize("value", LIMITS)
def test_row_models_keep_the_first_and_last_instants_as_stated(value: str) -> None:
    for read in _generated_times(value):
        assert read().isoformat() == value.replace("Z", "+00:00")


@pytest.mark.parametrize(
    "mutation", ["unknown_column", "duplicate_index", "bad_unique", "partition_key"]
)
def test_invalid_physical_intent_is_refused(tmp_path: Path, mutation: str) -> None:
    data = compiler_document()
    table = data["schema"][0]
    table["customProperties"] = table["customProperties"][1:]
    index = table["customProperties"][0]["value"][0]
    if mutation == "unknown_column":
        index["fields"] = ["missing"]
    elif mutation == "duplicate_index":
        table["customProperties"][0]["value"].append({**index, "fields": ["id"]})
    elif mutation == "bad_unique":
        index["unique"] = True
    else:
        table["customProperties"].append(
            {"property": "kn.partition", "value": {"strategy": "hash", "fields": ["coverage"]}}
        )
    with pytest.raises(ContractError):
        load_contract(write_document(tmp_path, data))


def test_canonical_outputs_ignore_object_key_order_and_bind_reference_payload(
    tmp_path: Path,
) -> None:
    data = compiler_document()
    data["schema"][0]["customProperties"] = []
    first = load_contract(write_document(tmp_path, data))
    path = tmp_path / "reordered.yaml"
    import yaml

    path.write_text(yaml.safe_dump(data, sort_keys=True))
    second = load_contract(path)
    assert first.digest == second.digest and artifacts(first) == artifacts(second)


def test_reference_definitions_participate_in_digest(tmp_path: Path) -> None:
    from tests.contracts.test_compiler import reference_catalog

    path = write_document(tmp_path, compiler_document())
    refs = reference_catalog(tmp_path)
    first = load_contract(path, references=refs)
    refs.write_text('{"entityClass":{"space.satellite":{"revision":2}}}')
    second = load_contract(path, references=refs)
    assert first.digest != second.digest
    assert artifacts(first) != artifacts(second)


def test_previous_manifest_cannot_delete_unmanaged_files(tmp_path: Path) -> None:
    output = tmp_path / "generated"
    contract = load_contract(SATCOM_CONTRACT)
    compile_contract(contract, output)
    protected = tmp_path / "protected.txt"
    protected.write_text("keep")
    (output / "manifest.json").write_text('{"artifacts":{"../protected.txt":"planted"}}')
    with pytest.raises(ContractError, match="managed"):
        compile_contract(contract, output)
    assert protected.read_text() == "keep"


@pytest.mark.parametrize("change", ["index", "references", "spatial"])
def test_additive_evolution_refuses_unimplemented_new_metadata(change: str) -> None:
    from dataclasses import replace

    from kn.contracts import Field
    from kn.contracts.evolution import additions

    previous = load_contract(SATCOM_CONTRACT)
    current = replace(previous, version="1.1.0")
    table = current.tables[0]
    if change == "index":
        table = replace(table, extensions_json='{"index":[]}')
    elif change == "references":
        current = replace(current, references_json='{"entityClass":{}}')
    else:
        table = replace(
            table,
            fields=(
                *table.fields,
                Field(
                    "area",
                    "example.area",
                    "string",
                    False,
                    False,
                    extensions_json='{"spatialProfile":{}}',
                ),
            ),
        )
    current = replace(current, tables=(table, *current.tables[1:]))
    with pytest.raises(ValueError, match="reviewed"):
        additions(previous, current)
