"""Split a parameter observation between its value, its own details and its shared template."""

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace

from pydantic import TypeAdapter, ValidationError

from kn.engine.mapping.units import unit
from kn.interchange.inventree.export.choose import NATIVE, PARAMETER, Candidate
from kn.interchange.inventree.export.model import METADATA, Blocked, ObjectChange
from kn.interchange.inventree.export.shapes import Group, Remote
from kn.interchange.ledger.model import Binding
from kn.interchange.ledger.series import observation_series
from kn.interchange.model import FieldId
from kn.keys.registry import DIGEST_TEXT

TEMPLATE = "parameter_template"
_NAME = "parameter.native_name"
_FIELD = "parameter.field_id"
_RAW = "parameter.raw_value"
_UNIT = "parameter.unit"
_QUANTITY = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_FIELD_ID = TypeAdapter(FieldId)
_FIELD_LIMIT = 128


def parameter_group(fields: list[Candidate]) -> Group:
    """The template reference is a series, never a native field containing a KN ID."""
    first = fields[0]
    by_id = {item.field_id: item for item in fields}
    label = by_id.get(_FIELD) or by_id.get(_NAME)
    name = str(label.value).strip() if label else ""
    series = first.series or name or _RAW
    template = _template_key(name or series)
    if not DIGEST_TEXT.fullmatch(series):
        series = _template_key(series)
    # The value comes first, because an object has the rights of its first field.
    values = tuple(item for item in fields if item.field_id == _RAW)
    values += tuple(item for item in fields if item.carrier == METADATA)
    details = tuple(item for item in fields if item.resource == TEMPLATE and item.field_id != _NAME)
    if label and name:
        details += (replace(label, resource=TEMPLATE, field_id=_NAME, native="name"),)
    return Group(
        PARAMETER,
        first.class_id,
        first.kn_id,
        series,
        values,
        first.subject_resource,
        template,
        details,
    )


def _template_key(value: str) -> str:
    """A template binding needs a dotted field ID, even for a condition digest."""
    if len(value) <= _FIELD_LIMIT:
        try:
            return _FIELD_ID.validate_python(value)
        except ValidationError:
            pass
    key = value if DIGEST_TEXT.fullmatch(value) else observation_series({PARAMETER: value})
    return f"parameter.{key}"


def templates(groups: tuple[Group, ...], objects: list[ObjectChange]) -> Iterator[Group]:
    """Only plan a shared template once, with the rights all its parameters share."""
    creates = {
        (item.kn_id, item.series)
        for item in objects
        if item.resource == PARAMETER and item.action == "create"
    }
    shared: dict[str, list[Group]] = defaultdict(list)
    for group in groups:
        if group.resource == PARAMETER and (group.kn_id, group.series) in creates:
            shared[group.template].append(group)
    for key, members in shared.items():
        yield _template(key, members)


def _template(key: str, members: list[Group]) -> Group:
    first = min(members, key=lambda group: group.subject_resource)
    # The details stay on the parameter, so their rights say nothing about the template.
    shown = (item for group in members for item in (*group.fields, *group.template_fields))
    rights = {item.rights for item in shown if item.carrier != METADATA}
    token = rights.pop() if len(rights) == 1 else "owner_private"
    fields = {item.field_id: item for group in members for item in group.template_fields}
    if _NAME not in fields:
        fields[_NAME] = Candidate(
            TEMPLATE,
            first.class_id,
            "",
            key,
            _NAME,
            "name",
            key,
            None,
            NATIVE,
            token,
            None,
            first.subject_resource,
            "",
            None,
        )
    shared = tuple(
        replace(fields[name], kn_id="", series=key, rights=token) for name in sorted(fields)
    )
    return Group(TEMPLATE, first.class_id, "", key, shared, first.subject_resource)


def check_units(
    groups: tuple[Group, ...],
    bindings: dict[tuple[str, str, str], Binding],
    remotes: dict[tuple[str, str], Remote],
    blocked: list[Blocked],
) -> tuple[Group, ...]:
    """Check values against the unit shared by every user of a template before adding parents."""
    symbols = _template_units(groups, bindings, remotes)
    accepted = []
    for group in groups:
        reason = _unit_error(group, symbols[group.template]) if group.template in symbols else None
        if reason:
            blocked.append(Blocked(group.resource, group.kn_id, group.series, reason))
        else:
            accepted.append(group)
    return tuple(accepted)


def _template_units(
    groups: tuple[Group, ...],
    bindings: dict[tuple[str, str, str], Binding],
    remotes: dict[tuple[str, str], Remote],
) -> dict[str, set[str]]:
    symbols: dict[str, set[str]] = defaultdict(set)
    for group in groups:
        if group.resource != PARAMETER or not group.fields:
            continue
        binding = bindings.get((TEMPLATE, "", group.template))
        remote = remotes.get((TEMPLATE, binding.counterpart_key)) if binding else None
        symbols[group.template].update(_symbols(group, remote))
    return symbols


def _symbols(group: Group, remote: Remote | None) -> set[str]:
    declared = [item.value for item in group.template_fields if item.field_id == _UNIT]
    if remote is not None:
        declared.append(remote.values.get(_UNIT))
    return {value.strip() for value in declared if isinstance(value, str) and value.strip()}


def _unit_error(group: Group, symbols: set[str]) -> str | None:
    if not symbols or not group.fields:
        return None
    if len(symbols) > 1:
        return "conflicting parameter.unit"
    (symbol,) = symbols
    values = (item.value for item in group.fields if item.field_id == _RAW)
    if any(not _quantity(value, symbol) for value in values):
        return "parameter.raw_value incompatible with parameter.unit"
    return None


def _quantity(value: object, symbol: str) -> bool:
    """Accept a plain number or a number bearing a compatible unit. Keep its original text."""
    text = str(value).strip()
    number = _QUANTITY.match(text)
    if number is None:
        return False
    suffix = text[number.end() :].strip()
    if not suffix or suffix == symbol:
        return True
    actual, expected = unit(suffix), unit(symbol)
    return actual is not None and expected is not None and actual.quantity == expected.quantity
