"""Typed field values, provenance instants and verification stamps."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from kn.contracts.diagnostics import ContractError, Location
from kn.contracts.field_exports import DATE_PATTERN, TIMESTAMP_PATTERN
from kn.contracts.model import canonical
from kn.contracts.sqlalchemy import INTEGER_MAX, INTEGER_MIN, PARTIAL_DATE
from kn.evidence.model import _redacted
from kn.evidence.records import NUMBER_INTEGER_DIGITS, NUMBER_SCALE, exact
from kn.identity.model import uuid7
from kn.instants import utc
from kn.interchange.errors import problem
from kn.interchange.model import FieldSpec
from kn.keys.forms import KN_ID_PATTERN, KeyFormError
from kn.keys.registry import DIGEST_TEXT, in_key_range
from kn.keys.typed import CLAIM_FORM

_PARTIAL = re.compile(PARTIAL_DATE)
_COMPLETE = re.compile(DATE_PATTERN)
_INSTANT = re.compile(TIMESTAMP_PATTERN)
_KN_ID = re.compile(KN_ID_PATTERN)
# kn-ontology derives a key from at most 65,536 bytes. The parts of an evidence key that a package
# does not state need less than the rest.
_MAX_PROVENANCE_BYTES = 64_000
_CONDITION = re.compile(r"^[a-z][a-z0-9_]*$")


def instant_problems(
    value: object, path: Location, *, rule: str = "provenance"
) -> list[ContractError]:
    """Reject a timestamp the pattern accepts but the calendar cannot place in UTC."""
    hint = "use a UTC timestamp with an explicit offset"
    if not isinstance(value, str) or _INSTANT.fullmatch(value) is None:
        return [problem(path, rule, hint)]
    try:
        utc(datetime.fromisoformat(value))
    except ValueError:
        return [problem(path, rule, hint)]
    return []


def validity_problems(value: dict[str, Any], path: Location) -> list[ContractError]:
    found: list[ContractError] = []
    start, end = value.get("valid_from"), value.get("valid_to")
    if start is not None:
        found.extend(instant_problems(start, (*path, "valid_from")))
    if end is not None:
        found.extend(instant_problems(end, (*path, "valid_to")))
    if start is None and end is None:
        found.append(problem(path, "validity", "set at least one end of the validity interval"))
    if (
        isinstance(start, str)
        and isinstance(end, str)
        and not found
        and datetime.fromisoformat(start) >= datetime.fromisoformat(end)
    ):
        found.append(problem(path, "validity", "use a half-open validity interval"))
    return found


def origin_problems(value: object, path: Location) -> list[ContractError]:
    if not isinstance(value, str):
        return [problem(path, "provenance", "use an origin URI")]
    try:
        _redacted(value)
    except ValueError:
        return [problem(path, "provenance", "store origin URIs after credential redaction")]
    return []


def claim_key_problem(path: Location) -> ContractError:
    error = KeyFormError(CLAIM_FORM)
    return problem(path, error.code, error.hint)


def provenance_problems(value: dict[str, Any], path: Location) -> list[ContractError]:
    found = origin_problems(value.get("origin_uri"), (*path, "origin_uri"))
    found.extend(instant_problems(value.get("fetched_at"), (*path, "fetched_at")))
    claim = value.get("claim_key")
    if not isinstance(claim, str) or not CLAIM_FORM.accepts(claim):
        found.append(claim_key_problem((*path, "claim_key")))
    return found or key_problems(value, path)


def key_problems(value: dict[str, Any], path: Location) -> list[ContractError]:
    """Refuse a provenance whose evidence would have no key.

    The import derives that key after it has archived the package, and a rebuild derives it again,
    so such a package would stop every later rebuild.
    """
    fetched = datetime.fromisoformat(value["fetched_at"])
    if not in_key_range(fetched):
        hint = "use a capture time from 1970-01-01 to 2149-06-06"
        return [problem((*path, "fetched_at"), "key.day", hint)]
    # The locator repeats the licence that the rights state.
    licence = str(value.get("licence"))
    stated = [value["origin_uri"], licence, licence]
    stated += [str(value.get(name)) for name in ("producer_instance_id", "record_version")]
    if len(canonical(stated).encode("ascii")) > _MAX_PROVENANCE_BYTES:
        hint = "shorten the origin URI, the record version and the licence"
        return [problem(path, "key.size", hint)]
    return []


def verification_problems(
    value: dict[str, Any], path: Location, *, scope: str, field_id: str | None = None
) -> list[ContractError]:
    """A stamp is a whole target. Omission means unverified; nulls are not a stamp."""
    found: list[ContractError] = []
    if value.get("scope") != scope:
        found.append(problem((*path, "scope"), "verification", "use the scope of this target"))
    if scope == "record" and "field_id" in value:
        found.append(
            problem((*path, "field_id"), "verification", "omit the field ID on a record target")
        )
    if scope == "field" and value.get("field_id") != field_id:
        found.append(problem((*path, "field_id"), "verification", "use the field ID of this field"))
    found.extend(
        instant_problems(
            value.get("human_verified_at"), (*path, "human_verified_at"), rule="verification"
        )
    )
    for name in ("target_version", "human_verification_decision_id"):
        token = value.get(name)
        if not isinstance(token, str) or DIGEST_TEXT.fullmatch(token) is None:
            found.append(problem((*path, name), "verification", "use a SHA-256 target digest"))
    reviewer = value.get("human_verified_by")
    if not isinstance(reviewer, str) or not reviewer.strip():
        found.append(
            problem((*path, "human_verified_by"), "verification", "name the human reviewer")
        )
    return found


def value_problems(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    """Check the value against the catalog kind. The hint does not repeat the value."""
    checker = _CHECKERS[spec.value_kind]
    return checker(value, spec, path)


def _text(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    if isinstance(value, str) and "\x00" not in value:
        return []
    return [problem(path, "value", "use text without NUL characters")]


def _enum(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    if value in spec.enum:
        return []
    return [problem(path, "value", "use a value of the field enum")]


def _integer(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    if type(value) is int and INTEGER_MIN <= value <= INTEGER_MAX:
        return []
    return [problem(path, "value", "use an integer in the BIGINT range")]


def _decimal(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    if not isinstance(value, str):
        return [problem(path, "value", "use an exact decimal string")]
    try:
        exact(Decimal(value), NUMBER_SCALE, NUMBER_INTEGER_DIGITS)
    except (InvalidOperation, ValueError):
        return [problem(path, "value", "use an exact decimal within the storage precision")]
    return []


def _boolean(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    if type(value) is bool:
        return []
    return [problem(path, "value", "use a JSON boolean")]


def _date(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    pattern = _PARTIAL if spec.partial_date else _COMPLETE
    if isinstance(value, str) and pattern.fullmatch(value) and _calendar(value, spec.partial_date):
        return []
    return [problem(path, "value", "use a partial ISO date")]


def _timestamp(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    return instant_problems(value, path)


def _kn_id(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    if not isinstance(value, str) or _KN_ID.fullmatch(value) is None:
        return [problem(path, "reference", "use a canonical kn: UUIDv7")]
    try:
        uuid7(value)
    except ValueError:
        return [problem(path, "reference", "use a canonical kn: UUIDv7")]
    return []


def _json(value: object, spec: FieldSpec, path: Location) -> list[ContractError]:
    del spec
    if not isinstance(value, dict) or any(not _condition(key, item) for key, item in value.items()):
        return [problem(path, "value", "use a condition object with snake_case keys and scalars")]
    return []


def _condition(key: object, value: object) -> bool:
    if not isinstance(key, str) or _CONDITION.fullmatch(key) is None:
        return False
    if isinstance(value, str):
        return "\x00" not in value
    if type(value) is int:
        return True
    if type(value) is float:
        return value == value and value not in {float("inf"), float("-inf")}
    return type(value) is bool or value is None


def _calendar(value: str, partial: bool) -> bool:
    del partial
    parts = [int(part) for part in value.split("-")]
    year = parts[0]
    month = parts[1] if len(parts) > 1 else 1
    day = parts[2] if len(parts) > 2 else 1
    if year < 1 or not 1 <= month <= 12:
        return False
    if len(parts) < 3:
        return True
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


_CHECKERS = {
    "text": _text,
    "enum": _enum,
    "integer": _integer,
    "decimal": _decimal,
    "boolean": _boolean,
    "date": _date,
    "timestamp": _timestamp,
    "kn_id": _kn_id,
    "json": _json,
}
