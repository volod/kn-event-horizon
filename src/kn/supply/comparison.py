"""Comparison profiles: when two parameter observations may be compared at all.

A distributor's parametric value and a datasheet measurement are compared only under a profile.
The strict profile `supply.parameter-strict-v1`, which the supply contract declares, requires the
same parameter, qualifier and normalized unit, and equal gate conditions: every condition the
parameter declares, compared after exact unit normalization. A condition stated on one side
only is a difference. Domains register narrower profiles with explicit gate conditions.
"""

from collections.abc import Mapping
from typing import Literal

from kn.review.model import Frozen, Text
from kn.supply.dictionary import Dictionary, DictionaryError
from kn.supply.parameters import ParameterObservation

STRICT_PROFILE = "supply.parameter-strict-v1"
type Difference = Literal["parameter", "qualifier", "unit", "condition"]


class ComparisonProfile(Frozen):
    profile_id: Text
    # None gates on every condition the parameter declares.
    gate_conditions: tuple[Text, ...] | None = None
    same_qualifier: bool = True


class Comparison(Frozen):
    comparable: bool
    difference: Difference | None = None
    detail: Text | None = None


STRICT = ComparisonProfile(profile_id=STRICT_PROFILE)
PROFILES: Mapping[str, ComparisonProfile] = {STRICT.profile_id: STRICT}


def profile(
    profile_id: str, registered: Mapping[str, ComparisonProfile] = PROFILES
) -> ComparisonProfile:
    found = registered.get(profile_id)
    if found is None:
        raise DictionaryError(f"unknown comparison profile {profile_id}")
    return found


def compare(
    first: ParameterObservation,
    second: ParameterObservation,
    dictionary: Dictionary,
    rules: ComparisonProfile = STRICT,
) -> Comparison:
    """Whether the two observations may be compared, or the first difference that forbids it."""
    if first.field_id != second.field_id:
        return Comparison(comparable=False, difference="parameter")
    definition = dictionary[first.field_id]
    if rules.same_qualifier and first.qualifier != second.qualifier:
        return Comparison(comparable=False, difference="qualifier")
    if first.normalized_unit != second.normalized_unit:
        return Comparison(comparable=False, difference="unit")
    gates = definition.conditions if rules.gate_conditions is None else rules.gate_conditions
    undeclared = sorted(set(gates) - set(definition.conditions))
    if undeclared:
        raise DictionaryError(f"{rules.profile_id} gates on undeclared {', '.join(undeclared)}")
    for name in gates:
        if first.condition(name) != second.condition(name):
            return Comparison(comparable=False, difference="condition", detail=name)
    return Comparison(comparable=True)
