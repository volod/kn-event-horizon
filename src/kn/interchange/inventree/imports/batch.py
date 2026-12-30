"""Archive one import, and read it back as the only input of the load.

The responses go to numbered part batches. The last batch holds one manifest with the instance
profile and the adapter profile, so a replay maps the archived bytes as the run did. Its commit is
what makes the import exist: parts without a manifest are never loaded.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from io import BytesIO
from itertools import batched
from typing import Any

from kn.archive import Archive
from kn.archive.model import (
    MAX_CAPTURES,
    ArchiveError,
    BatchKey,
    Capture,
    Limits,
    Metadata,
    Retention,
    deletion_scope,
)
from kn.contracts.model import canonical
from kn.interchange.inventree.capture import RIGHTS, response_capture
from kn.interchange.inventree.imports.acquire import Acquired, keeps_fields
from kn.interchange.inventree.imports.gaps import Listing
from kn.interchange.inventree.imports.pages import (
    Native,
    ObjectKey,
    document,
    item_key,
    one,
    parse,
)
from kn.interchange.inventree.imports.source import InstanceSource
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import Reply
from kn.review.model import digest

IMPORT_BATCH = "inventree-import"
MANIFEST_KEY = "manifest"
MANIFEST_MIME = "application/vnd.kn.inventree-import.v1+json"
_MANIFEST_VERSION = 1
_PAGE, _METADATA, _LOOKUP = "page", "metadata", "lookup"
# The metadata of a bound object, read in its turn.
_TURN = "turn"
_ABSENT = 404
_INVALID = "inventree_import_manifest"


@dataclass(frozen=True, slots=True)
class Item:
    """One object as a response stated it, with a JSON Pointer to it."""

    resource: str
    key: str
    native: Native
    pointer: str
    capture: Metadata


@dataclass(slots=True)
class Collected:
    """Everything that one archived import says."""

    key: BatchKey
    manifest: Metadata
    config: dict[str, Any]
    adapter: InventreeProfile
    server: dict[str, Any]
    items: dict[str, dict[str, Item]] = field(default_factory=dict)
    complete: frozenset[str] = frozenset()
    # What the metadata of an unbound object holds, which can claim a binding.
    metadata: dict[ObjectKey, Native] = field(default_factory=dict)
    # The metadata of every object that was asked and can hold fields of KN there.
    carried: dict[ObjectKey, Item] = field(default_factory=dict)
    # The bound objects among them, in the order of the reads.
    turned: list[ObjectKey] = field(default_factory=list)
    # How many objects take turns, how many this import read, and the runs of a full turn.
    metadata_reads: dict[str, int] = field(default_factory=dict)
    # Bound objects that the instance answered 404 for.
    missing: dict[ObjectKey, Metadata] = field(default_factory=dict)
    responses: list[Metadata] = field(default_factory=list)

    @property
    def fetched_at(self) -> datetime:
        return self.manifest.fetched_at

    def fetches(self) -> frozenset[str]:
        """The fetches of the objects that this import states."""
        read = (item for items in self.items.values() for item in items.values())
        return frozenset(item.capture.fetch_id for item in (*read, *self.carried.values()))

    def withdrawn_since(self, archive: Archive) -> bool:
        """Whether a capture that this import read was withdrawn after the read."""
        return any(map(archive.is_tombstoned, (self.manifest, *self.responses)))


def commit(
    archive: Archive,
    key: BatchKey,
    attempt: int,
    source: InstanceSource,
    instance: Instance,
    acquired: Acquired,
    server: dict[str, Any],
    code: str,
) -> None:
    """Commit the responses, then the manifest that names them."""
    named = list(_named(acquired))
    limits = Limits(instance.max_response_bytes, instance.max_response_bytes)
    parts = []
    for number, group in enumerate(batched(named, MAX_CAPTURES), 1):
        # A part of an earlier, interrupted attempt is never reused.
        part = key.model_copy(update={"batch_id": f"inventree-part-{attempt}-{number:04d}"})
        captures = (response_capture(instance, name, reply, code) for name, reply in group)
        archive.commit(part, captures, limits=limits)
        parts.append(part.batch_id)
    manifest = {
        "version": _MANIFEST_VERSION,
        "server": server,
        "config": source.config,
        "adapter": source.adapter.model_dump(mode="json"),
        "parts": parts,
        "metadata_reads": acquired.turn.summary(),
        "complete": [item.resource for item in acquired.listings if item.complete],
        "since": {
            item.resource: item.since.isoformat() for item in acquired.listings if item.since
        },
    }
    body = canonical(manifest).encode("ascii")
    fetched_at = max(reply.fetched_at for _, reply in named)
    capture = Capture(
        key=MANIFEST_KEY,
        origin_uri=f"urn:kn:inventree-import:{source.stream.source_id}",
        fetched_at=fetched_at,
        body=BytesIO(body),
        config_sha256=source.config_digest,
        code_sha256=code,
        retention=Retention(
            access=RIGHTS,
            deletion_scope=deletion_scope(source.stream.source_id),
            expires_at=fetched_at + timedelta(days=instance.retention_days),
        ),
        mime_type=MANIFEST_MIME,
    )
    archive.commit(key, (capture,), limits=Limits(len(body), len(body)))


def committed(archive: Archive, key: BatchKey) -> bool:
    try:
        archive.batch(key)
    except ArchiveError as error:
        if error.code != "archive_file_missing":
            raise
        return False
    return True


def read(archive: Archive, key: BatchKey) -> Collected:
    """The archived import. A withdrawn page leaves its objects out; a lost part is an error."""
    found = next(iter(archive.read_batch(key)), None)
    if found is None:
        raise ArchiveError("capture_tombstoned")
    metadata, body = found
    collected, parts = _manifest(key, metadata, body)
    for part in parts:
        for capture, payload in archive.read_batch(key.model_copy(update={"batch_id": part})):
            _collect(collected, capture, payload)
    return collected


def complete_listing(archive: Archive, key: BatchKey) -> Listing | None:
    """What an archived import listed completely. Nothing is known when its manifest is withdrawn."""
    found = next(iter(archive.read_batch(key)), None)
    if found is None:
        return None
    collected, parts = _manifest(key, *found)
    pages = (key.model_copy(update={"batch_id": part}) for part in parts)
    return Listing(min(archive.batch(part).first_capture_at for part in pages), collected.complete)


def _named(acquired: Acquired) -> Iterator[tuple[str, Reply]]:
    for listing in acquired.listings:
        for number, reply in enumerate(listing.replies, 1):
            yield f"{_PAGE}.{listing.resource}.{number:04d}", reply
    for (resource, key), reply in acquired.metadata.items():
        yield f"{_METADATA}.{resource}.{key}", reply
    for (resource, key), reply in acquired.lookups.items():
        yield f"{_LOOKUP}.{resource}.{key}", reply
    for (resource, key), reply in acquired.turned.items():
        yield f"{_TURN}.{resource}.{key}", reply


def _manifest(key: BatchKey, metadata: Metadata, body: bytes) -> tuple[Collected, tuple[str, ...]]:
    try:
        data = json.loads(body)
        if metadata.mime_type != MANIFEST_MIME or data["version"] != _MANIFEST_VERSION:
            raise ValueError
        config = data["config"]
        if digest(config) != metadata.config_sha256:
            raise ValueError
        adapter = InventreeProfile.model_validate(data["adapter"])
        complete = frozenset(data["complete"])
        collected = Collected(key, metadata, config, adapter, data["server"], complete=complete)
        collected.metadata_reads = data["metadata_reads"]
        return collected, tuple(data["parts"])
    except (KeyError, TypeError, ValueError):
        raise ArchiveError(_INVALID) from None


def _collect(collected: Collected, capture: Metadata, payload: bytes) -> None:
    collected.responses.append(capture)
    kind, resource, key = capture.key.split(".", 2)
    if kind == _PAGE:
        items = collected.items.setdefault(resource, {})
        for index, native in enumerate(parse(payload).items):
            found = item_key(native)
            items.setdefault(found, Item(resource, found, native, f"/results/{index}", capture))
    elif kind == _LOOKUP:
        if capture.status == _ABSENT:
            collected.missing[resource, key] = capture
        else:
            item = Item(resource, key, one(payload), "", capture)
            collected.items.setdefault(resource, {}).setdefault(key, item)
    elif kind in {_METADATA, _TURN}:
        if kind == _TURN:
            collected.turned.append((resource, key))
        if capture.status != _ABSENT:
            _collect_metadata(collected, kind, (resource, key), capture, payload)
    else:
        raise ArchiveError(_INVALID)


def _collect_metadata(
    collected: Collected, kind: str, key: ObjectKey, capture: Metadata, payload: bytes
) -> None:
    held = _metadata(payload)
    if kind == _METADATA:
        collected.metadata[key] = held
    mapping = collected.adapter.resource(key[0])
    if mapping is not None and keeps_fields(mapping):
        collected.carried[key] = Item(*key, held, "/metadata", capture)


def _metadata(payload: bytes) -> Native:
    found = document(payload)
    held = found.get("metadata") if isinstance(found, dict) else None
    return held if isinstance(held, dict) else {}
