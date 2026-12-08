"""The shared book-rights fixture: every KN export suite runs `check_export` against it.

The pinned fixture book is staged through `kn book import` under five rights reviews, each as its
own enabled source. An export suite wraps its export in a function that receives the evidence
audience of one reader and the cases, and reports, per book source, the rows it wrote and the
rows it counted as excluded. `check_export` then holds every export to the same rule: a book
reaches a reader only when its current export audience does, and every row it leaves out is
counted. A book the export's audience does not know is never released.
"""

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from book_ocr.testing.knowledge_package import write_fixture_package

from kn.books.contract import LOCAL_ONLY, REDISTRIBUTABLE
from kn.books.importer import import_book_package
from kn.books.rights import BookPolicy, BookRights, Reader, current_rights, reader_audience
from kn.evidence.ranking import Audience
from tests.books.conftest import write_source

READERS: tuple[Reader, ...] = ("owner", "shared")


@dataclass(frozen=True, slots=True)
class Review:
    name: str
    licence: str
    export_policy: str
    owner_approved: bool
    readers: frozenset[Reader]

    @property
    def source_id(self) -> str:
        return f"space:book-{self.name}"

    @property
    def policy(self) -> BookPolicy:
        redistribution = "permitted" if self.export_policy == "permitted" else "forbidden"
        return BookPolicy.model_validate(
            {
                "licence": self.licence,
                "export_policy": self.export_policy,
                "redistribution": redistribution,
                "owner_export_approved": self.owner_approved,
            }
        )


REVIEWS = (
    Review("local-only", LOCAL_ONLY, "forbidden", False, frozenset()),
    Review("local-unapproved", LOCAL_ONLY, "owner_private", False, frozenset()),
    Review("owner-private", LOCAL_ONLY, "owner_private", True, frozenset({"owner"})),
    Review("redistributable-forbidden", REDISTRIBUTABLE, "forbidden", False, frozenset()),
    Review("redistributable", REDISTRIBUTABLE, "permitted", False, frozenset(READERS)),
)


@dataclass(frozen=True, slots=True)
class BookCase:
    """One staged import of the fixture book: its evidence and its classified proposal rows."""

    review: Review
    summary: dict[str, Any]
    evidence: tuple[dict[str, Any], ...]
    proposals: tuple[dict[str, Any], ...]

    @property
    def source_id(self) -> str:
        return self.review.source_id

    @property
    def rights(self) -> BookRights:
        return current_rights(self.review.policy)


@dataclass(frozen=True, slots=True)
class Exported:
    """What one export wrote and excluded, as row counts by book source ID."""

    written: Mapping[str, int] = field(default_factory=dict)
    excluded: Mapping[str, int] = field(default_factory=dict)


type Export = Callable[[Audience, Sequence[BookCase]], Exported]


def stage_cases(root: Path) -> tuple[BookCase, ...]:
    packages = {
        licence: write_fixture_package(root / licence, licence=licence)
        for licence in (LOCAL_ONLY, REDISTRIBUTABLE)
    }
    return tuple(_stage(review, packages[review.licence], root) for review in REVIEWS)


def _stage(review: Review, package: Path, root: Path) -> BookCase:
    rights: dict[str, object] = {
        "terms_uri": "https://owner.example/book-rights",
        "reviewer": "book-owner",
        "reviewed_at": "2026-12-02T00:00:00Z",
        "licence": review.licence,
        "permission": "granted",
        "export_policy": review.export_policy,
        "retention_days": 3650,
    }
    if review.owner_approved:
        rights["owner_export_approval_reference"] = f"owner-export-{review.name}"
    source = write_source(
        root / "sources" / review.name,
        identity__source_id=review.source_id,
        rights=rights,
        raw={
            "format": "blob",
            "retention_days": 3650,
            "redistribution": review.policy.redistribution,
        },
    )
    summary = import_book_package(package, source, root / "data")
    directory = Path(summary["report"]).parent
    evidence = json.loads((directory / "evidence.json").read_bytes())
    proposals = json.loads((directory / "reconciliation.json").read_bytes())["rows"]
    return BookCase(review, summary, tuple(evidence), tuple(proposals))


def audience_for(reader: Reader, cases: Iterable[BookCase]) -> Audience:
    """The audience an export for `reader` uses, built from each book's current review."""
    return reader_audience(reader, {case.source_id: case.rights for case in cases})


def check_export(export: Export, cases: Sequence[BookCase]) -> None:
    """A book reaches only its readers, every withheld row is counted, and unknown books stay out."""
    for reader in READERS:
        result = export(audience_for(reader, cases), cases)
        for case in cases:
            written = result.written.get(case.source_id, 0)
            excluded = result.excluded.get(case.source_id, 0)
            if reader in case.review.readers:
                assert written > 0, (reader, case.review.name)
                assert excluded == 0, (reader, case.review.name)
            else:
                assert written == 0, (reader, case.review.name)
                assert excluded > 0, (reader, case.review.name)
        unknown = export(reader_audience(reader, {}), cases)
        assert not any(unknown.written.get(case.source_id, 0) for case in cases), reader
        assert all(unknown.excluded.get(case.source_id, 0) for case in cases), reader


@pytest.fixture(scope="session")
def book_rights_cases(tmp_path_factory: pytest.TempPathFactory) -> tuple[BookCase, ...]:
    """The fixture book under every rights review, for any export suite."""
    return stage_cases(tmp_path_factory.mktemp("book-rights"))
