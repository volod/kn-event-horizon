"""The shared attribute dictionary: typed parameter definitions fixed by the coverage matrix.

A parameter has a value type, the quantity types its units may have, the unit of a curve's x axis,
and the closed set of condition names an observation may state. Units resolve in the shared unit
registry. Domains add parameters through `Dictionary.extend`; a domain never redefines one.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from kn.engine.mapping.units import Unit, unit
from kn.supply.coverage import COVERAGE_PATH, load
from kn.supply.coverage_model import Coverage, DictionaryRow, ValueType

# Value types whose numbers carry a unit; the others are dimensionless by construction.
UNIT_VALUES: frozenset[ValueType] = frozenset({"quantity", "range", "curve", "dimensions"})


class DictionaryError(ValueError):
    """A parameter definition or extension breaks the dictionary rules."""


@dataclass(frozen=True, slots=True)
class Parameter:
    id: str
    profile: str
    field: str
    value: ValueType
    units: tuple[Unit, ...]
    by_modality: bool
    x_unit: Unit | None
    conditions: tuple[str, ...]
    owner: str

    @property
    def quantities(self) -> frozenset[str]:
        """Quantity types an observation's unit may have; empty means any registry unit."""
        return frozenset(item.quantity for item in self.units)

    def admits(self, symbol: Unit) -> bool:
        return self.value in UNIT_VALUES and (
            self.by_modality or symbol.quantity in self.quantities
        )


def _resolved(symbol: str, label: str) -> Unit:
    found = unit(symbol)
    if found is None:
        raise DictionaryError(f"{label}: unit {symbol} is not in the unit registry")
    return found


def parameter(row: DictionaryRow, owner: str) -> Parameter:
    """The typed definition of one parameter row."""
    label = f"parameter {row.id}"
    if row.id is None or row.value is None or row.conditions is None:
        raise DictionaryError(f"row {row.row} is not a parameter definition")
    return Parameter(
        id=row.id,
        profile=row.profile,
        field=row.field,
        value=row.value,
        units=tuple(_resolved(symbol, label) for symbol in row.admissible_units),
        by_modality=row.unit_rule == "by_modality",
        x_unit=None if row.x_unit is None else _resolved(row.x_unit, label),
        conditions=row.conditions,
        owner=owner,
    )


@dataclass(frozen=True, slots=True)
class Dictionary:
    parameters: Mapping[str, Parameter]

    def __getitem__(self, parameter_id: str) -> Parameter:
        found = self.parameters.get(parameter_id)
        if found is None:
            raise DictionaryError(f"unknown attribute dictionary parameter {parameter_id}")
        return found

    def __iter__(self) -> Iterator[Parameter]:
        return iter(self.parameters.values())

    def __len__(self) -> int:
        return len(self.parameters)

    def extend(self, rows: Iterable[DictionaryRow], owner: str) -> "Dictionary":
        """A dictionary with a domain's parameters; reusing a defined ID is refused."""
        added = dict(self.parameters)
        for row in rows:
            definition = parameter(row, owner)
            if definition.id in added:
                raise DictionaryError(
                    f"{owner} redefines parameter {definition.id} of {added[definition.id].owner}"
                )
            added[definition.id] = definition
        return Dictionary(added)


SUPPLY_OWNER = "supply-model-contracts"


def from_coverage(coverage: Coverage) -> Dictionary:
    """The supply-owned parameters of a fixed matrix."""
    rows = (row for row in coverage.attribute_dictionary.rows if row.decision == "parameter")
    return Dictionary({}).extend(rows, SUPPLY_OWNER)


def load_dictionary(root: Path) -> Dictionary:
    """The dictionary of the checked-in matrix under a project root."""
    return from_coverage(load(root / COVERAGE_PATH))
