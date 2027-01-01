"""The series that tells one binding of a subject from another.

An object binds once, so its series is empty. An observation's series is the SHA-256 of the
canonical condition set that keeps it apart from the other observations of its subject. That
digest is the value package export writes as the `series` condition when the set cannot travel
as wire keys. A parameter template has no KN ID. Its series is the attribute-dictionary field
it stands for. Only an observation names the template that it was given.
"""

import re
from collections.abc import Mapping

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.ledger.checks import kn_id, problem
from kn.interchange.ledger.keys import digest
from kn.interchange.ledger.model import Binding
from kn.keys.registry import DIGEST_TEXT

_FIELD = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+$")
_FIELD_LIMIT = 128


def observation_series(conditions: Mapping[str, object]) -> str:
    """SHA-256 of one observation's canonical condition set."""
    if not conditions:
        raise ValueError("an observation series needs its conditions")
    return digest(dict(conditions))


def binding_series(row: Binding, kind: str | None, path: Location) -> list[ContractError]:
    """The series and KN ID that fit this class. An unknown class is reported elsewhere."""
    if kind is None:
        return []
    if kind == "object":
        return _object_series(row, path) + _no_template(row, path)
    return _observed_series(row, path)


def _object_series(row: Binding, path: Location) -> list[ContractError]:
    found = kn_id(row.subject, (*path, "kn_id"))
    if row.series != "":
        found.append(problem((*path, "series"), "key", "leave the series empty for an object"))
    return found


def _observed_series(row: Binding, path: Location) -> list[ContractError]:
    if row.kn_id is None:
        return _template(row, path)
    found = kn_id(row.kn_id, (*path, "kn_id"))
    if not _observation_key(row.series):
        found.append(problem((*path, "series"), "key", "name the series of this observation"))
    if row.template_key == "":
        found.append(problem((*path, "template_key"), "key", "name the template or leave it null"))
    return found


def _no_template(row: Binding, path: Location) -> list[ContractError]:
    if row.template_key is None:
        return []
    return [problem((*path, "template_key"), "key", "only an observation has a template")]


def _template(row: Binding, path: Location) -> list[ContractError]:
    found = _no_template(row, path)
    if not _field_key(row.series):
        found.append(problem((*path, "series"), "key", "name the attribute field of a template"))
    redirected = row.redirect_state != "none" or row.redirect_kn_id is not None
    if redirected or row.status == "redirected":
        found.append(problem(path, "binding", "keep a template from redirecting"))
    return found


def _observation_key(value: str) -> bool:
    return DIGEST_TEXT.fullmatch(value) is not None or _field_key(value)


def _field_key(value: str) -> bool:
    return len(value) <= _FIELD_LIMIT and _FIELD.fullmatch(value) is not None
