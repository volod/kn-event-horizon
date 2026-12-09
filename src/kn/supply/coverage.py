"""Completeness checks for the vendor information coverage matrix.

The matrix proposes the supply field IDs before the contracts fix them. These checks keep it
complete: every specification item has field IDs or an exclusion, every documented channel field is
classified, every field the matrix defines is used, and every attribute dictionary proposal row has
a decision. The specification-table comparison lives in the tests, which read the specification.
"""

import json
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import yaml

from kn.engine.mapping.units import unit
from kn.supply.coverage_model import Coverage, DictionaryRow, Group, Item

COVERAGE_PATH = Path("contracts/core/supply/coverage.yaml")
GLOBAL_PROFILE = "ALL"
PARAMETER_PREFIX = "param"
# A native entry ending in this suffix classifies every field below its prefix.
WILDCARD = ".*"


class CoverageError(ValueError):
    """The matrix is incomplete or inconsistent; `problems` lists every finding."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def load(path: Path) -> Coverage:
    """Parse and type-check the matrix; ASCII is required like every generated artifact."""
    text = path.read_text(encoding="utf-8")
    if not text.isascii():
        raise CoverageError([f"{path}: the coverage matrix must be ASCII"])
    return Coverage.model_validate(yaml.safe_load(text))


def check(root: Path) -> Coverage:
    """Load the matrix under a project root and raise on any completeness problem."""
    coverage = load(root / COVERAGE_PATH)
    proposal = root / coverage.attribute_dictionary.proposal
    found = problems(coverage, _proposal_rows(proposal))
    if found:
        raise CoverageError(found)
    return coverage


def problems(coverage: Coverage, proposal_rows: list[tuple[int, str, str]]) -> list[str]:
    defined = _defined_fields(coverage.groups)
    channel_mapped = {
        field_id
        for channel in coverage.channels
        for entry in channel.fields
        for field_id in entry.mapped
    }
    return [
        *_duplicates("group", (group.id for group in coverage.groups)),
        *_duplicates("field", (field.id for group in coverage.groups for field in group.fields)),
        *_duplicates("channel", (channel.id for channel in coverage.channels)),
        *_group_problems(coverage.groups, defined, channel_mapped),
        *_unit_problems(coverage),
        *_channel_problems(coverage, defined),
        *_dictionary_problems(coverage, defined, proposal_rows),
    ]


def unclassified(coverage: Coverage, channel_id: str, delivered: Iterable[str]) -> list[str]:
    """Problems for each delivered native field that the channel does not classify.

    A source run, sample or investigation report lists the native fields a channel delivered;
    every one must be mapped, raw-only or excluded in the matrix. A blocked channel classifies
    none, so all its delivered fields are reported.
    """
    channel = next((item for item in coverage.channels if item.id == channel_id), None)
    if channel is None:
        raise CoverageError([f"the coverage matrix has no channel {channel_id}"])
    natives = {native for entry in channel.fields for native in entry.natives}
    prefixes = tuple(native.removesuffix("*") for native in natives if native.endswith(WILDCARD))
    return [
        f"{channel_id}: native field {name} is not classified in the coverage matrix"
        for name in sorted(set(delivered))
        if name not in natives and not name.startswith(prefixes)
    ]


def parameter_id(profile: str, field: str) -> str:
    """Proposed shared-dictionary ID; profile-qualified because field names repeat."""
    scope = [] if profile == GLOBAL_PROFILE else [profile.lower()]
    return ".".join([PARAMETER_PREFIX, *scope, field])


def _proposal_rows(path: Path) -> list[tuple[int, str, str]]:
    document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return [
        (record["source_row"], record["values"]["profile"], record["values"]["field_id"])
        for record in document["records"]
    ]


def _defined_fields(groups: Iterable[Group]) -> set[str]:
    return {field.id for group in groups for field in group.fields}


def _duplicates(kind: str, values: Iterable[str]) -> Iterator[str]:
    for value, count in sorted(Counter(values).items()):
        if count > 1:
            yield f"duplicate {kind} {value!r}"


def _group_problems(
    groups: Iterable[Group], defined: set[str], channel_mapped: set[str]
) -> Iterator[str]:
    referenced: set[str] = set()
    for group in groups:
        for item in group.items:
            referenced.update(item.fields)
            yield from _item_problems(
                f"{group.id}: {item.content!r}", item, defined, channel_mapped
            )
    for field_id in sorted(defined - referenced):
        yield f"field {field_id} is defined but no group item uses it"


def _item_problems(
    label: str, item: Item, defined: set[str], channel_mapped: set[str]
) -> Iterator[str]:
    for field_id in sorted(set(item.fields) - defined):
        yield f"{label} names undefined field {field_id}"
    if not item.fields:
        return
    sourced = bool(channel_mapped & set(item.fields))
    if not sourced and item.unsourced is None:
        yield f"{label}: no studied channel maps its fields; record why as unsourced"
    if sourced and item.unsourced is not None:
        yield f"{label}: a studied channel maps its fields; remove the stale unsourced note"


def _unit_problems(coverage: Coverage) -> Iterator[str]:
    """Quantity fields store a normalized registry unit; parameter units resolve in the registry."""
    fields = [field for group in coverage.groups for field in group.fields]
    for field in fields:
        found = None if field.unit is None else unit(field.unit)
        if field.unit is not None and (found is None or found.normalized != field.unit):
            yield f"field {field.id}: unit {field.unit} is not a normalized registry unit"
    for row in coverage.attribute_dictionary.rows:
        symbols = (*row.admissible_units, *((row.x_unit,) if row.x_unit else ()))
        yield from (
            f"dictionary row {row.row}: unit {symbol} is not in the unit registry"
            for symbol in symbols
            if unit(symbol) is None
        )


def _channel_problems(coverage: Coverage, defined: set[str]) -> Iterator[str]:
    for channel in coverage.channels:
        natives = [native for entry in channel.fields for native in entry.natives]
        yield from (f"{channel.id}: {issue}" for issue in _duplicates("native field", natives))
        for entry in channel.fields:
            for field_id in sorted(set(entry.mapped) - defined):
                yield f"{channel.id}: {entry.natives[0]} maps to undefined field {field_id}"


def _dictionary_problems(
    coverage: Coverage, defined: set[str], proposal_rows: list[tuple[int, str, str]]
) -> Iterator[str]:
    dictionary = coverage.attribute_dictionary
    rows = {row.row: row for row in dictionary.rows}
    yield from _duplicates("dictionary row", (str(row.row) for row in dictionary.rows))
    expected = {number: (profile, field) for number, profile, field in proposal_rows}
    for number in sorted(set(expected) - set(rows)):
        yield f"proposal row {number} {'.'.join(expected[number])} has no decision"
    for number in sorted(set(rows) - set(expected)):
        yield f"dictionary row {number} is not in the proposal"
    for number in sorted(set(rows) & set(expected)):
        row = rows[number]
        if (row.profile, row.field) != expected[number]:
            yield f"dictionary row {number} names {row.profile}.{row.field}, not the proposal row"
        yield from _row_problems(row, dictionary.decisions.keys(), defined)
    yield from _duplicates(
        "parameter id", (row.id for row in dictionary.rows if row.id is not None)
    )


def _row_problems(row: DictionaryRow, decisions: Iterable[str], defined: set[str]) -> Iterator[str]:
    label = f"dictionary row {row.row}"
    if row.decision not in set(decisions):
        yield f"{label}: decision {row.decision} has no declared owner"
    for field_id in sorted(set(row.maps_to) - defined):
        yield f"{label} maps to undefined field {field_id}"
    if row.id is not None and row.id != parameter_id(row.profile, row.field):
        yield f"{label}: parameter id must be {parameter_id(row.profile, row.field)}"
