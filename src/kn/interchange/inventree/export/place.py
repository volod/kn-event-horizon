"""Place each object of a plan in the counterpart: bind the object it already has, or create it.

A create is recorded before it is sent (`creates`). After a stop, the object that the create may
have made is found by its natural key and bound, so an apply resumes without a second object.

A create that InvenTree refused made no object. Its record is closed, so a later apply sends it again.

A create can replace an object that InvenTree no longer has. Its binding ends first. After a stop the
object has no binding, and the create goes on like any other one. The owner may have entered the same
object again, so apply looks for one before it creates.
"""

import logging
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from kn.interchange.inventree.export.creates import CreateLog
from kn.interchange.inventree.export.errors import ExportError, RefusedError
from kn.interchange.inventree.export.model import ExportPlan, ObjectChange, PlanConflict
from kn.interchange.inventree.export.shapes import members
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.keys import object_reference
from kn.interchange.ledger.model import Binding, Provenance
from kn.interchange.ledger.refs import next_version
from kn.interchange.model import EXPORT_POLICIES
from kn.interchange.sync.session import Session

logger = logging.getLogger(__name__)
RECORD_VERSION = "1"
# The native field of a parameter that names its template.
_TEMPLATE = "template"


class Writer(Protocol):
    """The counterpart calls apply makes. `write` and `read` use canonical JSON text."""

    def create(self, resource: str, body: dict[str, object]) -> str:
        """Create one object and return its counterpart key."""

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        """Send one field value."""

    def read(self, resource: str, key: str, field_id: str, intended: str) -> str:
        """Return the counterpart's current JSON value of the field that `intended` is sent to."""

    def current(self, resource: str, key: str, field_id: str, shown: str) -> str:
        """The JSON value of the whole field, in the form in which a plan shows it as `shown`."""

    def moved(self, binding: Binding) -> bool:
        """Whether the object stands elsewhere than KN put it. A failed read is no answer."""

    def exists(self, resource: str, key: str) -> bool:
        """Whether the counterpart still has the object. A failed read is no answer."""

    def find(self, resource: str, body: dict[str, object], kn_id: str) -> tuple[str, ...]:
        """Keys of objects that the create `body` may have made, not bound to another KN ID."""

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        """Store the KN binding on the object's metadata."""


@dataclass(frozen=True, slots=True)
class Placed:
    """The binding of an object. `created` is true when this apply has just created it."""

    binding: Binding
    created: bool


def place(
    item: ObjectChange,
    session: Session,
    writer: Writer,
    adapter: InventreeProfile,
    keys: dict[tuple[str, str, str], str],
    owned: set[tuple[str, str]],
    at: datetime,
    origin: str,
) -> Placed:
    existing = _stored(session, item)
    if existing is not None and _ends(item, existing, session, writer, at):
        existing = None
    if existing is not None:
        keys[object_key(item)] = existing.counterpart_key
        return Placed(existing, False)
    mapping = adapter.resource(item.resource)
    if item.action == "update" and item.counterpart_key is not None:
        # The plan found this unbound object by its natural key: bind it, never create another.
        key, created, template = item.counterpart_key, False, None
    else:
        body = _body(item, mapping, keys, owned)
        key, created = _create(item, body, session, writer)
        template = body.get(_TEMPLATE)
    if mapping is not None and mapping.binding == "metadata" and mapping.model is not None:
        writer.metadata(mapping.model, key, item.kn_id, _version(session, item, key))
    binding = replace(
        _binding(session, item, key, at, origin),
        template_key=None if template is None else str(template),
    )
    session.bind(binding)
    keys[object_key(item)] = key
    return Placed(binding, created)


def _ends(
    item: ObjectChange, existing: Binding, session: Session, writer: Writer, at: datetime
) -> bool:
    """End the binding that the plan replaces, unless its object is there after all."""
    if item.action != "create" or existing.counterpart_key != item.counterpart_key:
        return False
    if writer.exists(item.resource, existing.counterpart_key):
        return False
    # Recorded first: whenever this binding has ended, the create looks for an object before it sends.
    create_log(session).begin(item.resource, item.kn_id, item.series)
    session.end(existing, at)
    return True


def create_log(session: Session) -> CreateLog:
    return CreateLog(session.journal.path.parent)


def _create(
    item: ObjectChange, body: dict[str, object], session: Session, writer: Writer
) -> tuple[str, bool]:
    """Send a create once. After a stop, the object it may have made is found and taken.

    The key of the object, and whether this call created it."""
    log = create_log(session)
    if not log.started(item.resource, item.kn_id, item.series):
        log.begin(item.resource, item.kn_id, item.series)
        return _sent(item, body, log, writer), True
    taken = {
        row.counterpart_key
        for row in session.rows().bindings
        if row.ended_at is None and row.resource == item.resource
    }
    found = [key for key in writer.find(item.resource, body, item.kn_id) if key not in taken]
    if len(found) > 1:
        raise ExportError("integrity_lost", "several objects may be the one a stopped create made")
    if found:
        logger.info("found the object of a stopped create resource=%s", item.resource)
        return found[0], False
    return _sent(item, body, log, writer), True


def _sent(item: ObjectChange, body: dict[str, object], log: CreateLog, writer: Writer) -> str:
    try:
        return writer.create(item.resource, body)
    except RefusedError:
        log.refuse(item.resource, item.kn_id, item.series)
        raise


def _body(
    item: ObjectChange,
    mapping: ResourceMapping | None,
    keys: dict[tuple[str, str, str], str],
    owned: set[tuple[str, str]],
) -> dict[str, object]:
    body = {key: _resolve(value, keys) for key, value in item.wire.items()}
    if mapping is None:
        return body
    body |= _flags(item, mapping, owned)
    # `wire` holds each reference by its counterpart key, which the KN ID must not replace.
    stated = {field.field_id for field in mapping.fields if field.values or field.reference}
    for field in item.fields:
        if field.carrier == "native" and field.field_id not in stated:
            body[field.native] = field.after
    return body


def _flags(
    item: ObjectChange, mapping: ResourceMapping, owned: set[tuple[str, str]]
) -> dict[str, bool]:
    """A flag KN owns is stated either way, so no server default stands for a KN value."""
    after = {field.field_id: field.after for field in item.fields if field.carrier == "native"}
    return {
        flag.native: any(value in flag.values for value in members(after.get(flag.field_id)))
        for flag in mapping.fields
        if flag.values and (item.resource, flag.field_id) in owned
    }


def _resolve(value: object, keys: dict[tuple[str, str, str], str]) -> object:
    if isinstance(value, dict) and set(value) >= {"resource", "kn_id", "series"}:
        found = keys.get((str(value["resource"]), str(value["kn_id"]), str(value["series"])))
        if found is None:
            raise ExportError("reference", "the plan names an object that is not bound")
        return int(found) if found.isdecimal() else found
    return value


def bind_conflict(
    session: Session,
    plan: ExportPlan,
    item: PlanConflict,
    keys: dict[tuple[str, str, str], str],
    at: datetime,
    origin: str,
) -> Binding:
    current = active_binding(session, item.resource, item.kn_id, item.series)
    if current is not None:
        return current
    change = ObjectChange(
        item.resource,
        item.class_id,
        item.kn_id,
        item.series,
        "update",
        item.counterpart_key,
        (),
        {},
        "owner_private",
    )
    binding = _binding(session, change, item.counterpart_key, at, origin)
    session.bind(binding)
    keys[object_key(change)] = item.counterpart_key
    return binding


def _binding(session: Session, item: ObjectChange, key: str, at: datetime, origin: str) -> Binding:
    rights = item.rights if item.rights in EXPORT_POLICIES else "owner_private"
    return Binding(
        session.counterpart_id,
        item.resource,
        item.class_id,
        key,
        item.kn_id or None,
        _version(session, item, key),
        at,
        "active",
        "none",
        None,
        None,
        rights,
        Provenance(
            object_reference(session.counterpart_id, item.resource, key, item.series),
            f"{origin.rstrip('/')}/{item.resource}/{key}",
            at,
            rights,
            RECORD_VERSION,
        ),
        item.series,
    )


def _version(session: Session, item: ObjectChange, key: str) -> str:
    return next_version(session.rows().bindings, item.resource, key)


def _stored(session: Session, item: ObjectChange) -> Binding | None:
    return active_binding(session, item.resource, item.kn_id, item.series)


def active_binding(session: Session, resource: str, kn_id: str, series: str) -> Binding | None:
    for item in session.rows().bindings:
        if item.ended_at is None and (item.resource, item.subject, item.series) == (
            resource,
            kn_id,
            series,
        ):
            return item
    return None


def bound_keys(session: Session) -> dict[tuple[str, str, str], str]:
    return {
        (item.resource, item.subject, item.series): item.counterpart_key
        for item in session.rows().bindings
        if item.ended_at is None
    }


def is_placed(item: ObjectChange, keys: dict[tuple[str, str, str], str]) -> bool:
    """Whether the object is bound, and not to the gone object that its create replaces."""
    key = keys.get(object_key(item))
    return key is not None and (item.action != "create" or key != item.counterpart_key)


def object_key(item: ObjectChange) -> tuple[str, str, str]:
    return (item.resource, item.kn_id, item.series)
