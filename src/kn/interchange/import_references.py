"""Refuse a package that names an unknown object, before the package is archived.

A field value names an object, and so does the subject of an observation or the source of a relation.
An archived package replays in every rebuild, so one that cannot be loaded would stop them all.
"""

from collections.abc import Iterable
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.engine.references import stated_object
from kn.identity.journal import Journal
from kn.identity.state import State
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.import_identity import (
    UNKNOWN_OBJECT,
    inactive_ids,
    object_source,
    owner_id,
    record_source,
    subject_owner,
)
from kn.interchange.model import InterchangeContract


def unknown_object() -> ContractError:
    return problem(("fields",), "reference", UNKNOWN_OBJECT)


def refuse_unknown(
    records: tuple[dict[str, Any], ...],
    contract: InterchangeContract,
    journal: Journal,
    producer: str,
    *,
    same: bool,
) -> None:
    """The objects that the package lists need no journal, which can be long."""
    listed = {str(item["kn_id"]): str(item["class"]) for item in records if "lifecycle" in item}
    for record in records:
        if "lifecycle" not in record and owner_id(record) in listed:
            _refuse_class(record, listed[owner_id(record)])
    outside = [record for record in records if not listed.keys() >= _named(record, contract)]
    if outside:
        _refuse_outside(outside, set(listed), contract, journal.state(), producer, same=same)


def _refuse_outside(
    records: list[dict[str, Any]],
    listed: set[str],
    contract: InterchangeContract,
    state: State,
    producer: str,
    *,
    same: bool,
) -> None:
    """Refuse an object that neither the package lists nor this instance knows."""
    # An import leaves out the records of an object that is retired or merged here.
    inactive = inactive_ids(state, tuple(records), producer, same=same)
    loaded = [record for record in records if owner_id(record) not in inactive]
    for record in loaded:
        # One that is linked already loads as before, whatever became of its subject since then.
        linked = state.link_owner(record_source(producer, record)) is not None
        if owner_id(record) not in listed and not linked:
            _refuse_subject(record, state, producer, same=same)
    for kn_id in {item for record in loaded for item in _object_ids(record, contract)} - listed:
        known = (
            kn_id in state.objects
            if same
            else stated_object(state, object_source(producer, kn_id), None) is not None
        )
        if not known:
            raise InterchangeError([unknown_object()])


def _refuse_subject(record: dict[str, Any], state: State, producer: str, *, same: bool) -> None:
    owner = subject_owner(state, producer, owner_id(record), same=same)
    if owner is None:
        raise InterchangeError([problem((f"{_end(record)}_kn_id",), "reference", UNKNOWN_OBJECT)])
    _refuse_class(record, state.objects[owner].entity_class)


def _refuse_class(record: dict[str, Any], known: str) -> None:
    """An object of another class cannot take the record, which would stop the load."""
    name = f"{_end(record)}_class"
    if record[name] != known:
        hint = "use the class of the object with this kn identifier"
        raise InterchangeError([problem((name,), "reference", hint)])


def _end(record: dict[str, Any]) -> str:
    return "subject" if "subject_kn_id" in record else "source"


def _named(record: dict[str, Any], contract: InterchangeContract) -> set[str]:
    return {owner_id(record), *_object_ids(record, contract)}


def _object_ids(record: dict[str, Any], contract: InterchangeContract) -> Iterable[str]:
    for field in record["fields"]:
        if "value" in field and contract.fields_by_id[field["field_id"]].value_kind == "kn_id":
            yield str(field["value"])
