"""Refuse an object value that names no known object, before the package is archived.

An archived package replays in every rebuild, so one that cannot be loaded would stop them all.
"""

from collections.abc import Iterable
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.engine.references import stated_object
from kn.identity.journal import Journal
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.import_identity import inactive_ids, object_source, owner_id
from kn.interchange.model import InterchangeContract


def unknown_object() -> ContractError:
    hint = "name an object of this package or of an earlier import"
    return problem(("fields",), "reference", hint)


def refuse_unknown(
    records: tuple[dict[str, Any], ...],
    contract: InterchangeContract,
    journal: Journal,
    producer: str,
    *,
    same: bool,
) -> None:
    """The objects that the package lists need no journal, which can be long."""
    listed = {str(record["kn_id"]) for record in records if "lifecycle" in record}
    outside = [record for record in records if not listed.issuperset(_object_ids(record, contract))]
    if not outside:
        return
    state = journal.state()
    # An import leaves out the records of an object that is retired or merged here.
    inactive = inactive_ids(state, tuple(outside), producer, same=same)
    loaded = [record for record in outside if owner_id(record) not in inactive]
    for kn_id in {item for record in loaded for item in _object_ids(record, contract)} - listed:
        known = (
            kn_id in state.objects
            if same
            else stated_object(state, object_source(producer, kn_id), None) is not None
        )
        if not known:
            raise InterchangeError([unknown_object()])


def _object_ids(record: dict[str, Any], contract: InterchangeContract) -> Iterable[str]:
    for field in record["fields"]:
        if "value" in field and contract.fields_by_id[field["field_id"]].value_kind == "kn_id":
            yield str(field["value"])
