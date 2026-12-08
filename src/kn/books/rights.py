"""Bind the package's declared class to the source's reviewed rights, and apply it at export.

`local-only` takes KN's most restrictive policy: nothing reaches a dashboard, an Obsidian
export, or an interchange package. `redistributable` is only the operator's declaration, so
KN's own reviewed export policy still decides; the package can narrow it, never widen it.

A book's evidence carries its class as the rights statement, so its IDs survive a later rights
review. An export therefore decides from the source's current review: `reader_audience` guards
both classes and releases only the books whose export audience reaches the export's reader.
A book an export does not know is never released.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from kn.books.contract import LICENCES, LOCAL_ONLY
from kn.books.locators import LOCATOR_KIND, parse_locator
from kn.engine.packages.files import PackageError
from kn.evidence import ranking

type Audience = Literal["none", "owner", "shared"]
# Who a KN export is written for: the owner's private exports, or anyone it is shared with.
type Reader = Literal["owner", "shared"]

_READERS: dict[Audience, frozenset[Reader]] = {
    "none": frozenset(),
    "owner": frozenset({"owner"}),
    "shared": frozenset({"owner", "shared"}),
}
DOCUMENTS = "documents"
EVIDENCE = "evidence"

_LOCAL_ONLY_POLICIES = frozenset({"forbidden", "owner_private"})
_FORBIDDEN = "forbidden"
_PERMITTED = "permitted"
_OWNER_PRIVATE = "owner_private"


class BookPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    licence: str
    export_policy: Literal["forbidden", "owner_private", "restricted", "permitted"]
    redistribution: Literal["forbidden", "restricted", "permitted"]
    owner_export_approved: bool


@dataclass(frozen=True, slots=True)
class BookRights:
    licence: str
    export_policy: str
    audience: Audience

    def row(self) -> dict[str, str]:
        return {
            "licence": self.licence,
            "export_policy": self.export_policy,
            "export_audience": self.audience,
        }


def book_rights(profile: BookPolicy, licence: str) -> BookRights:
    if profile.licence != licence:
        raise PackageError("licence_mismatch")
    if licence == LOCAL_ONLY and (
        profile.export_policy not in _LOCAL_ONLY_POLICIES or profile.redistribution != _FORBIDDEN
    ):
        raise PackageError("rights_exceed_licence")
    return BookRights(licence, profile.export_policy, export_audience(profile))


def export_audience(profile: BookPolicy) -> Audience:
    """Who may receive a book row in any KN export."""
    if profile.export_policy == _PERMITTED:
        return "shared"
    if profile.export_policy == _OWNER_PRIVATE and profile.owner_export_approved:
        return "owner"
    return "none"


def current_rights(policy: BookPolicy) -> BookRights:
    """A book's rights under its source's current review, as an export must read them."""
    return book_rights(policy, policy.licence)


def reaches(audience: Audience, reader: Reader) -> bool:
    return reader in _READERS[audience]


def reader_audience(
    reader: Reader, books: Mapping[str, BookRights], rights: frozenset[str] | None = None
) -> ranking.Audience:
    """The evidence audience of an export for `reader`; `books` maps source IDs to rights."""
    released = frozenset(
        source_id for source_id, item in books.items() if reaches(item.audience, reader)
    )
    return ranking.Audience(name=reader, rights=rights, guarded=LICENCES, released=released)


def named_audience(name: str, rights: frozenset[str] | None) -> ranking.Audience:
    """An operator's audience: a restricted one releases no book, whatever it permits."""
    guarded = frozenset() if rights is None else LICENCES
    return ranking.Audience(name=name, rights=rights, guarded=guarded)


@dataclass(frozen=True, slots=True)
class ExportRows:
    """The rows an export may write for its audience, and the count it left out by kind."""

    rows: tuple[Mapping[str, Any], ...]
    excluded: dict[str, int]


def export_evidence(rows: Iterable[Mapping[str, Any]], audience: ranking.Audience) -> ExportRows:
    """Evidence rows the audience permits; a withheld book also counts its documents."""
    kept: list[Mapping[str, Any]] = []
    withheld = 0
    documents: set[tuple[str, str]] = set()
    for row in rows:
        if audience.permits(row["rights"], row["source_id"]):
            kept.append(row)
            continue
        withheld += 1
        if row["rights"] in LICENCES and row["locator_kind"] == LOCATOR_KIND:
            documents.add((row["source_id"], parse_locator(row["locator"]).doc_id))
    excluded = {EVIDENCE: withheld, DOCUMENTS: len(documents)}
    return ExportRows(tuple(kept), {kind: count for kind, count in excluded.items() if count})


def export_proposals(
    rows: Iterable[Mapping[str, Any]], licence: str, source_id: str, audience: ranking.Audience
) -> ExportRows:
    """One book's classified proposal rows (concepts, terms, mappings, relations), all or none."""
    found = tuple(rows)
    if audience.permits(licence, source_id):
        return ExportRows(found, {})
    return ExportRows((), dict(sorted(Counter(row["kind"] for row in found).items())))
