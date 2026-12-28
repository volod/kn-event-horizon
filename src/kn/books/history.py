"""Verify the package's publication history and hold the corpus to it.

The history names every document part, every publication of a part with its predecessor, and the
publications a reader finds now. A package holds exactly the current documents. KN checks the
record's links, the segmentation descriptors it names, and each document's bytes and metadata.
kn-ontology derives every part, revision and publication key again from the fields it identifies.
"""

import hashlib
from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from kn.books.contract import (
    CORPUS_DIRECTORY,
    DOCUMENT_KEY,
    DOCUMENT_SUFFIX,
    PART_KEY,
    PART_KIND,
    PUBLICATION_KEY,
    PUBLICATION_KIND,
    REVISION_KIND,
    SEGMENTATION_PREFIX,
    SEGMENTATION_ROLE,
    SEGMENTATION_SUFFIX,
)
from kn.engine.packages.files import PackageError
from kn.keys.registry import Digest, derived

PartKey = Annotated[str, Field(pattern=PART_KEY.pattern)]
RevisionKey = Annotated[str, Field(pattern=DOCUMENT_KEY.pattern)]
PublicationKey = Annotated[str, Field(pattern=PUBLICATION_KEY.pattern)]
Name = Annotated[str, Field(min_length=1)]
Index = Annotated[int, Field(ge=0)]


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Part(_Row):
    document: PartKey
    segmentation_sha256: Digest
    node_id: Name
    part_index: Index


class Publication(_Row):
    publication: PublicationKey
    document: PartKey
    revision: RevisionKey
    text_sha256: Digest
    previous: PublicationKey | None = None


class Continuity(_Row):
    document: PartKey
    continues: PartKey
    relation: Literal["same-blocks", "shares-blocks"]


class PublicationHistory(_Row):
    schema_id: Literal["book-ocr.publication-history"]
    schema_version: Literal["1.0.0"]
    kind: Literal["book-ocr-publication-history"]
    source_sha256: Digest
    history_id: Name
    segmentation_sha256: Digest
    parts: tuple[Part, ...] = Field(min_length=1)
    publications: tuple[Publication, ...] = Field(min_length=1)
    continuity: tuple[Continuity, ...] = ()
    current: tuple[PublicationKey, ...] = Field(min_length=1)

    def summary(self) -> dict[str, Any]:
        return {
            "history_id": self.history_id,
            "segmentation_sha256": self.segmentation_sha256,
            "publications": len(self.publications),
            "current": len(self.current),
        }


class _SegmentPart(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)

    node_id: Name
    part_index: Index


class _Segmentation(BaseModel):
    """The places a descriptor defines; its block runs stay in the archived package."""

    model_config = ConfigDict(strict=True, frozen=True)

    source_sha256: Digest
    parts: tuple[_SegmentPart, ...] = Field(min_length=1)


def history_path(source_sha256: str) -> str:
    return f"{CORPUS_DIRECTORY}publication-history-{source_sha256}.json"


def segmentation_path(digest: str) -> str:
    return f"{SEGMENTATION_PREFIX}{digest}{SEGMENTATION_SUFFIX}"


def read_history(
    files: Mapping[str, bytes], roles: Mapping[str, str], source_sha256: str
) -> PublicationHistory:
    """The verified history of the package's source; `roles` lists every verified member.

    The member checks already require exactly one history, named for the source.
    """
    path = history_path(source_sha256)
    try:
        history = PublicationHistory.model_validate_json(files[path])
    except ValidationError:
        raise PackageError("member_shape", path) from None
    if history.source_sha256 != source_sha256:
        raise PackageError("history_source", path)
    _check_segmentations(history, files, roles)
    _check_chain(history, path)
    _check_continuity(history, path)
    _check_current(history, path)
    _check_keys(history, path)
    return history


def check_documents(
    history: PublicationHistory, documents: Mapping[str, tuple[bytes, Mapping[str, Any]]]
) -> None:
    """The corpus is the current publications: `documents` maps a path to its bytes and metadata."""
    rows = {row.publication: row for row in history.publications}
    current = {
        f"{CORPUS_DIRECTORY}{rows[key].revision}{DOCUMENT_SUFFIX}": rows[key]
        for key in history.current
    }
    differing = sorted(current.keys() ^ documents.keys())
    if differing:
        raise PackageError("history_document", differing[0])
    for path, row in current.items():
        data, metadata = documents[path]
        named = tuple(
            metadata.get(field)
            for field in ("document_key", "document_part", "publication", "previous_publication")
        )
        if hashlib.sha256(data).hexdigest() != row.text_sha256 or named != (
            row.revision,
            row.document,
            row.publication,
            row.previous,
        ):
            raise PackageError("history_document", path)


def _check_segmentations(
    history: PublicationHistory, files: Mapping[str, bytes], roles: Mapping[str, str]
) -> None:
    places: dict[str, set[tuple[str, int]]] = {}
    for part in history.parts:
        digest = part.segmentation_sha256
        path = segmentation_path(digest)
        if digest not in places:
            if roles.get(path) != SEGMENTATION_ROLE:
                raise PackageError("missing_member", path)
            places[digest] = _places(files[path], digest, history.source_sha256, path)
        if (part.node_id, part.part_index) not in places[digest]:
            raise PackageError("history_segmentation", path)
    members = {path for path, role in roles.items() if role == SEGMENTATION_ROLE}
    unnamed = sorted(members - {segmentation_path(digest) for digest in places})
    if unnamed:
        raise PackageError("history_segmentation", unnamed[0])


def _places(data: bytes, digest: str, source_sha256: str, path: str) -> set[tuple[str, int]]:
    try:
        record = _Segmentation.model_validate_json(data)
    except ValidationError:
        raise PackageError("member_shape", path) from None
    if hashlib.sha256(data).hexdigest() != digest or record.source_sha256 != source_sha256:
        raise PackageError("history_segmentation", path)
    return {(part.node_id, part.part_index) for part in record.parts}


def _check_chain(history: PublicationHistory, path: str) -> None:
    """Each part has one first publication and no fork, and a predecessor is listed before."""
    parts = {part.document for part in history.parts}
    listed: dict[str, str] = {}
    followed: set[str] = set()
    rooted: set[str] = set()
    for row in history.publications:
        if row.previous is None:
            sound = row.document not in rooted
            rooted.add(row.document)
        else:
            sound = listed.get(row.previous) == row.document and row.previous not in followed
            followed.add(row.previous)
        if not sound or row.publication in listed:
            raise PackageError("history_chain", path)
        listed[row.publication] = row.document
    if rooted != parts or len(parts) != len(history.parts):
        raise PackageError("history_chain", path)


def _check_continuity(history: PublicationHistory, path: str) -> None:
    """A relation joins a part to a part of another segmentation, both in this history."""
    segmentations = {part.document: part.segmentation_sha256 for part in history.parts}
    for row in history.continuity:
        new, old = segmentations.get(row.document), segmentations.get(row.continues)
        if new is None or old is None or new == old:
            raise PackageError("history_chain", path)


def _check_keys(history: PublicationHistory, path: str) -> None:
    """Every key is the one its own fields derive, including those of superseded publications.

    A later key embeds an earlier one: a revision names its part, and a publication its revision
    and predecessor. The chain check already placed each of them in this history.
    """
    sound = all(
        derived(
            PART_KIND,
            part.document,
            {
                "source_sha256": history.source_sha256,
                "segmentation_sha256": part.segmentation_sha256,
                "node_id": part.node_id,
                "part_index": part.part_index,
            },
        )
        for part in history.parts
    ) and all(
        derived(
            REVISION_KIND, row.revision, {"document": row.document, "text_sha256": row.text_sha256}
        )
        and derived(
            PUBLICATION_KIND,
            row.publication,
            {
                "document": row.document,
                "history_id": history.history_id,
                "revision": row.revision,
                "previous": row.previous,
            },
        )
        for row in history.publications
    )
    if not sound:
        raise PackageError("history_key", path)


def _check_current(history: PublicationHistory, path: str) -> None:
    """A current publication is its part's latest, under the current segmentation."""
    segmentations = {part.document: part.segmentation_sha256 for part in history.parts}
    heads = {row.document: row.publication for row in history.publications}
    latest = {
        publication
        for document, publication in heads.items()
        if segmentations[document] == history.segmentation_sha256
    }
    if len(set(history.current)) != len(history.current) or not latest >= set(history.current):
        raise PackageError("history_current", path)
