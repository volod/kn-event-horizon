"""Decide from content whether an import says anything new, and where an update cursor starts."""

from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from operator import itemgetter

from kn.contracts.model import decimal_text
from kn.identity.state import State
from kn.interchange.inventree.crosswalks import Crosswalk
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.binding_key import stated_kn_id
from kn.interchange.inventree.imports.ledger import LedgerView
from kn.interchange.inventree.imports.scope import MANUFACTURER_PART, PART
from kn.interchange.inventree.imports.source import FULL_LISTING
from kn.interchange.inventree.mapping import ResourceMapping
from kn.review.model import digest

type Digests = Mapping[str, Mapping[str, str]]


def record_digests(collected: Collected, known: Digests) -> Digests:
    """The digest of every record that KN reads, by resource and key.

    An update cursor lists only recent changes, so the other records are those that the last import
    knew. Otherwise a shorter list would look like a change.
    """
    result: dict[str, dict[str, str]] = {}
    for mapping in collected.adapter.resources:
        resource = mapping.resource
        natives = sorted(_natives(mapping))
        found = {} if resource in collected.complete else dict(known.get(resource, {}))
        for key, item in collected.items.get(resource, {}).items():
            read = {name: _text(item.native[name]) for name in natives if name in item.native}
            found[key] = digest(read)
        result[resource] = found
    return result


def cursor_records(collected: Collected, digests: Digests) -> Digests:
    """The digests that the next import needs: those of the resources that a cursor can shorten."""
    if collected.config["cursor"]["strategy"] == FULL_LISTING:
        return {}
    listed = (item.resource for item in collected.adapter.resources if item.cursor.field)
    return {resource: digests[resource] for resource in listed}


def content_token(
    collected: Collected,
    current: LedgerView,
    crosswalks: tuple[Crosswalk, ...] = (),
    known: Digests | None = None,
) -> str:
    """A digest of every record that KN reads, with what else decides its claims.

    Fields outside the adapter profile, such as a stock total, do not count. The order of a list
    does not count either. A reviewed crosswalk is part of the token, so adding one is a change.
    Fields in the metadata are compared by `unchanged.py`, because each import reads other objects.
    """
    records = record_digests(collected, {}) if known is None else known
    claimed = [
        (*key, stated)
        for key, held in sorted(collected.metadata.items())
        if (stated := stated_kn_id(held)) is not None
    ]
    writes = [
        (*key, sent[0].recorded_at.isoformat())
        for key, sent in sorted(
            current.last_writes(collected.fetched_at).items(), key=itemgetter(0)
        )
    ]
    return digest(
        {
            "code": collected.manifest.code_sha256,
            "config": collected.manifest.config_sha256,
            "adapter": collected.adapter.schema_digest,
            "records": records,
            "metadata": claimed,
            "missing": sorted(collected.missing),
            "writes": writes,
            "crosswalks": [item.model_dump(mode="json") for item in crosswalks],
        }
    )


def last_changes(
    state: State, source_id: str, resources: tuple[ResourceMapping, ...], overlap: timedelta
) -> dict[str, datetime]:
    """Where each update cursor starts: the last change that KN tracked, less the overlap.

    A resource that KN never read has no entry, so its first listing is full.
    """
    cursors = {item.resource for item in resources if item.cursor.field is not None}
    latest: dict[str, datetime] = {}
    for version in state.versions.values():
        resource, _, key = version.record.key.partition(":")
        if version.record.source != source_id or resource not in cursors or "/" in key:
            continue
        changed = version.source_updated_at
        if changed is not None and (resource not in latest or changed > latest[resource]):
            latest[resource] = changed
    return {resource: changed - overlap for resource, changed in latest.items()}


def _natives(mapping: ResourceMapping) -> Iterator[str]:
    yield from (item.native for item in mapping.mappings)
    yield from mapping.semantic
    if mapping.subject is not None:
        yield from mapping.subject.natives
    if mapping.resource == MANUFACTURER_PART:
        # It decides which KN object the internal part stands for.
        yield PART


def _text(value: object) -> object:
    if isinstance(value, list):
        return [_text(item) for item in value]
    if isinstance(value, Decimal):
        return _decimal(value)
    return value if value is None or isinstance(value, str | bool | int) else str(value)


def _decimal(value: Decimal) -> str:
    try:
        return decimal_text(value)
    except ValueError:
        # Too long to write out. Import ignores it as a value; its exact parts still mark a change.
        sign, digits, exponent = value.as_tuple()
        if not isinstance(exponent, int):
            raise
        coefficient = "".join(map(str, digits)).rstrip("0")
        return f"{'-' if sign else ''}{coefficient}E{exponent + len(digits) - len(coefficient)}"
