"""Parameter observations: a published reading typed by the attribute dictionary.

`observe` checks a reading against its dictionary parameter and normalizes it exactly. Numbers
convert to the registry's normalized unit with the rule that produced them; the original value
and unit are kept. Conditions use only the parameter's declared names. Limit qualifiers carry
minimum and maximum values only, so a typical value never shares a field with a guaranteed one.
A value that the source leaves out has a missing reason instead, and never a number.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, ClassVar, Literal, Self

from pydantic import Field, model_validator

from kn.contracts.model import canonical, decimal_text
from kn.engine.mapping.units import Unit, unit
from kn.evidence.vocabulary import MissingReason
from kn.identity.model import KnId
from kn.review.model import Frozen, Text
from kn.supply.coverage_model import MODALITY_CONDITION
from kn.supply.dictionary import UNIT_VALUES, Dictionary, DictionaryError, Parameter
from kn.supply.rows import Amount, Observed, Provenance

type Qualifier = Literal[
    "measured", "declared", "derived", "absolute_maximum", "recommended_operating"
]
LIMIT_QUALIFIERS = frozenset({"absolute_maximum", "recommended_operating"})


class ConditionQuantity(Frozen):
    """A numeric condition such as a supply voltage; the unit resolves in the registry."""

    value: Amount
    unit: Text

    def normalized(self) -> tuple[Decimal, str]:
        found = unit(self.unit)
        if found is None:
            raise DictionaryError(f"condition unit {self.unit} is not in the unit registry")
        return _convert(found, self.value), found.normalized


type Condition = Text | ConditionQuantity


class Reading(Frozen):
    """A parameter value as a source publishes it, or why it gives none, before normalization."""

    field_id: Text
    qualifier: Qualifier
    raw_value: Text | None = None
    missing_reason: MissingReason | None = None
    subject_version: Text | None = None
    unit: Text | None = None
    minimum: Amount | None = None
    typical: Amount | None = None
    maximum: Amount | None = None
    text: Text | None = None
    items: tuple[Text, ...] | None = Field(default=None, min_length=1)
    dimensions: tuple[Amount, ...] | None = Field(default=None, min_length=2)
    points: tuple[tuple[Amount, Amount], ...] | None = Field(default=None, min_length=1)
    x_unit: Text | None = None
    conditions: Mapping[str, Condition] = Field(default_factory=dict)
    native_name: Text | None = None
    native_code: Text | None = None

    @property
    def numbers(self) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
        return self.minimum, self.typical, self.maximum


class ParameterObservation(Observed):
    TABLE: ClassVar[str] = "parameter_observations"
    KEY: ClassVar[str] = "observation_id"
    LABEL: ClassVar[str] = "parameter"
    subject_kn_id: KnId
    field_id: Text
    qualifier: Qualifier
    subject_version: Text | None = None
    missing_reason: MissingReason | None = None
    raw_value: Text | None = None
    unit: Text | None = None
    value_min: Amount | None = None
    value_typ: Amount | None = None
    value_max: Amount | None = None
    normalized_unit: Text | None = None
    conversion_rule: Text | None = None
    value_text: Text | None = None
    conditions: Mapping[str, Condition] = Field(default_factory=dict)
    native_name: Text | None = None
    native_code: Text | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if (self.raw_value is None) == (self.missing_reason is None):
            raise ValueError("state a value or a missing reason, not both and not neither")
        numbers = (self.value_min, self.value_typ, self.value_max)
        if self.missing_reason is not None:
            typed = (*numbers, self.value_text, self.unit, self.normalized_unit)
            if any(value is not None for value in (*typed, self.conversion_rule)):
                raise ValueError("a missing value has no number, text or unit")
            return self
        if (self.normalized_unit is None) != (self.conversion_rule is None):
            raise ValueError("a normalized unit needs the conversion rule that produced it")
        if self.qualifier in LIMIT_QUALIFIERS and self.value_typ is not None:
            raise ValueError("a limit states minimum and maximum, never a typical value")
        if all(value is None for value in numbers) == (self.value_text is None):
            raise ValueError("state numbers or a text value, not both and not neither")
        stated = [value for value in numbers if value is not None]
        if stated != sorted(stated):
            raise ValueError("stated numbers keep minimum <= typical <= maximum")
        return self

    def condition(self, name: str) -> tuple[object, ...] | None:
        """A condition value comparable across units; None when the reading does not state it."""
        value = self.conditions.get(name)
        if value is None or isinstance(value, str):
            return None if value is None else ("token", value)
        return ("quantity", *value.normalized())

    def content(self) -> dict[str, Any]:
        return {
            "subject_kn_id": self.subject_kn_id,
            "subject_version": self.subject_version,
            "field_id": self.field_id,
            "native_name": self.native_name,
            "native_code": self.native_code,
            "missing_reason": self.missing_reason,
            "raw_value": self.raw_value,
            "unit": self.unit,
            "value_min": self.value_min,
            "value_typ": self.value_typ,
            "value_max": self.value_max,
            "normalized_unit": self.normalized_unit,
            "conversion_rule": self.conversion_rule,
            "value_text": self.value_text,
            "qualifier": self.qualifier,
            "conditions_json": conditions_json(self.conditions),
        }


def conditions_json(conditions: Mapping[str, Condition]) -> str:
    """The canonical condition set; {} when unconditioned."""
    return canonical(
        {
            name: value
            if isinstance(value, str)
            else {"unit": value.unit, "value": decimal_text(value.value)}
            for name, value in conditions.items()
        }
    )


def observe(
    dictionary: Dictionary, subject_kn_id: str, reading: Reading, provenance: Provenance
) -> ParameterObservation:
    """Type a published reading by its dictionary parameter; DictionaryError explains a refusal."""
    definition = dictionary[reading.field_id]
    _check_conditions(definition, reading.conditions)
    if reading.missing_reason is None:
        values = _values(definition, reading)
    else:
        values = _no_value(definition, reading)
    return ParameterObservation.model_validate(
        {
            **provenance.model_dump(),
            **values,
            "subject_kn_id": subject_kn_id,
            "subject_version": reading.subject_version,
            "field_id": reading.field_id,
            "missing_reason": reading.missing_reason,
            "raw_value": reading.raw_value,
            "qualifier": reading.qualifier,
            "unit": reading.unit,
            "conditions": dict(reading.conditions),
            "native_name": reading.native_name,
            "native_code": reading.native_code,
        }
    )


def _check_conditions(definition: Parameter, conditions: Mapping[str, Condition]) -> None:
    undeclared = sorted(set(conditions) - set(definition.conditions))
    if undeclared:
        raise DictionaryError(f"{definition.id}: undeclared conditions {', '.join(undeclared)}")
    if definition.by_modality and not isinstance(conditions.get(MODALITY_CONDITION), str):
        raise DictionaryError(f"{definition.id}: state the sensor modality that selects the unit")
    for value in conditions.values():
        if not isinstance(value, str):
            value.normalized()


def _no_value(definition: Parameter, reading: Reading) -> dict[str, Any]:
    """A missing value has no value columns; a value beside the reason is refused, never dropped."""
    if _stated(reading) or (reading.raw_value, reading.unit, reading.x_unit) != (None,) * 3:
        raise DictionaryError(f"{definition.id}: a missing value states only its reason")
    return {}


def _values(definition: Parameter, reading: Reading) -> dict[str, Any]:
    _check_shape(definition, reading)
    if definition.value not in UNIT_VALUES:
        if reading.unit is not None:
            raise DictionaryError(f"{definition.id}: a {definition.value} value has no unit")
        return _unitless(definition, reading)
    measured = _unit(definition, reading.unit)
    if definition.value == "dimensions" and reading.dimensions is not None:
        numbers = [decimal_text(_convert(measured, value)) for value in reading.dimensions]
        return {**_rule(measured), "value_text": canonical(numbers)}
    if definition.value == "curve":
        return {**_rule(measured), "value_text": _curve(definition, reading, measured)}
    if definition.value == "range" and reading.minimum is None and reading.maximum is None:
        raise DictionaryError(f"{definition.id}: a range states a minimum or a maximum")
    low, typical, high = (
        None if value is None else _convert(measured, value) for value in reading.numbers
    )
    return {**_rule(measured), "value_min": low, "value_typ": typical, "value_max": high}


def _stated(reading: Reading) -> set[str]:
    """The names of the value shapes that a reading states."""
    shapes = {
        "numbers": any(value is not None for value in reading.numbers),
        "text": reading.text is not None,
        "items": reading.items is not None,
        "dimensions": reading.dimensions is not None,
        "points": reading.points is not None,
    }
    return {name for name, present in shapes.items() if present}


def _check_shape(definition: Parameter, reading: Reading) -> None:
    """A reading states exactly the shape its value type stores."""
    expected = _EXPECTED[definition.value]
    if _stated(reading) != {expected}:
        raise DictionaryError(f"{definition.id}: a {definition.value} value states {expected}")


_EXPECTED = {
    "quantity": "numbers",
    "range": "numbers",
    "count": "numbers",
    "text": "text",
    "enum": "text",
    "list": "items",
    "dimensions": "dimensions",
    "curve": "points",
}


def _unitless(definition: Parameter, reading: Reading) -> dict[str, Any]:
    if definition.value == "count":
        if any(
            value is not None and value != value.to_integral_value() for value in reading.numbers
        ):
            raise DictionaryError(f"{definition.id}: a count is a whole number")
        low, typical, high = reading.numbers
        return {"value_min": low, "value_typ": typical, "value_max": high}
    if definition.value == "list" and reading.items is not None:
        if len(set(reading.items)) != len(reading.items):
            raise DictionaryError(f"{definition.id}: list items repeat")
        return {"value_text": canonical(list(reading.items))}
    return {"value_text": reading.text}


def _unit(definition: Parameter, symbol: str | None) -> Unit:
    if symbol is None:
        raise DictionaryError(f"{definition.id}: a {definition.value} value states its unit")
    found = unit(symbol)
    if found is None:
        raise DictionaryError(f"{definition.id}: unit {symbol} is not in the unit registry")
    if not definition.admits(found):
        raise DictionaryError(f"{definition.id}: unit {symbol} measures {found.quantity}")
    return found


def _convert(measured: Unit, value: Decimal) -> Decimal:
    try:
        return measured.convert(value).number
    except ValueError as error:
        raise DictionaryError(f"conversion from {measured.symbol} would round: {error}") from error


def _rule(measured: Unit) -> dict[str, str]:
    return {"normalized_unit": measured.normalized, "conversion_rule": measured.rule}


def _curve(definition: Parameter, reading: Reading, measured: Unit) -> str:
    axis = None if reading.x_unit is None else unit(reading.x_unit)
    expected = definition.x_unit
    if axis is None or expected is None or axis.quantity != expected.quantity:
        symbol = None if expected is None else expected.symbol
        raise DictionaryError(f"{definition.id}: state the x axis in a unit like {symbol}")
    points = [
        [decimal_text(_convert(axis, x)), decimal_text(_convert(measured, y))]
        for x, y in reading.points or ()
    ]
    return canonical({"points": points, "x_unit": axis.normalized})
