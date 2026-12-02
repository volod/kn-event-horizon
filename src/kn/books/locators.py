"""Page-and-span evidence locators from the package's citation sidecars.

A locator names a PDF page and a character span of a projected document:
`page=<n>;chars=<start>-<end>;doc=<doc-id>`. A span that touches an uncertainty marker is
refused as evidence, and so is a span that leaves its block or names another page.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from kn.books.contract import CITATIONS_SUFFIX, CORPUS_DIRECTORY, DOCUMENT_SUFFIX, MARKER
from kn.books.package import BookPackage
from kn.engine.packages.files import PackageError
from kn.evidence.vocabulary import LocatorKind

LOCATOR_KIND: LocatorKind = "page"
_LOCATOR = re.compile(r"page=(\d+);chars=(\d+)-(\d+);doc=(\S+)")


@dataclass(frozen=True, slots=True, order=True)
class Span:
    doc_id: str
    page: int
    start: int
    end: int

    def locator(self) -> str:
        return f"page={self.page};chars={self.start}-{self.end};doc={self.doc_id}"


def parse_locator(locator: str) -> Span:
    match = _LOCATOR.fullmatch(locator)
    if match is None:
        raise ValueError("not a page-and-span locator")
    page, start, end, doc_id = match.groups()
    return Span(doc_id, int(page), int(start), int(end))


@dataclass(frozen=True, slots=True)
class Block:
    block_id: str
    page: int
    start: int
    end: int

    def holds(self, span: Span, block_id: str | None) -> bool:
        named = block_id is None or block_id == self.block_id
        return named and self.start <= span.start and span.end <= self.end


@dataclass(frozen=True, slots=True)
class Document:
    doc_id: str
    path: str
    length: int
    blocks: tuple[Block, ...]
    markers: tuple[tuple[int, int], ...]

    def evidence_spans(self) -> Iterator[Span]:
        """Each block, split around its markers; marker text never becomes evidence."""
        for block in self.blocks:
            cursor = block.start
            for start, end in self.markers:
                if block.start <= start < block.end:
                    if start > cursor:
                        yield Span(self.doc_id, block.page, cursor, start)
                    cursor = max(cursor, end)
            if block.end > cursor:
                yield Span(self.doc_id, block.page, cursor, block.end)

    def refusal(self, span: Span, block_id: str | None = None) -> str | None:
        """Why a cited span cannot be evidence, or None when it resolves."""
        if not 0 <= span.start < span.end <= self.length:
            return "out_of_range"
        block = next(
            (item for item in self.blocks if item.holds(span, block_id)),
            None,
        )
        if block is None:
            return "outside_block"
        if block.page != span.page:
            return "page_mismatch"
        if any(start < span.end and span.start < end for start, end in self.markers):
            return "marker"
        return None


def corpus_index(package: BookPackage) -> dict[str, Document]:
    page_count = int(package.manifest["source"]["page_count"])
    documents: dict[str, Document] = {}
    for path in package.members("document"):
        doc_id = path.removeprefix(CORPUS_DIRECTORY)
        citations = CORPUS_DIRECTORY + doc_id.removesuffix(DOCUMENT_SUFFIX) + CITATIONS_SUFFIX
        if package.roles.get(citations) != "citations":
            raise PackageError("missing_citations", path)
        try:
            documents[doc_id] = _document(
                package, path, doc_id, package.json(citations), page_count
            )
        except (KeyError, TypeError, ValueError) as error:
            if isinstance(error, PackageError):
                raise
            raise PackageError("member_shape", citations) from None
    return documents


def _document(
    package: BookPackage, path: str, doc_id: str, sidecar: dict[str, Any], page_count: int
) -> Document:
    text = package.decoded(path)
    if sidecar["doc_id"] != doc_id:
        raise PackageError("citation_document", path)
    blocks: list[Block] = []
    markers: list[tuple[int, int]] = []
    for page in sidecar["pages"]:
        number = int(page["page"])
        if not 1 <= number <= page_count:
            raise PackageError("citation_page", path)
        for block in page["blocks"]:
            blocks.append(_block(block, number, text, path, markers))
    declared = set(markers)
    if any((found.start(), found.end()) not in declared for found in MARKER.finditer(text)):
        raise PackageError("undeclared_marker", path)
    return Document(doc_id, path, len(text), tuple(blocks), tuple(sorted(declared)))


def _block(
    block: dict[str, Any], page: int, text: str, path: str, markers: list[tuple[int, int]]
) -> Block:
    """One cited block; its markers must cover exactly a marker token inside it."""
    item = Block(block["block_id"], page, int(block["char_start"]), int(block["char_end"]))
    if not 0 <= item.start <= item.end <= len(text):
        raise PackageError("citation_span", path)
    for marker in block["markers"]:
        start, end = int(marker["char_start"]), int(marker["char_end"])
        inside = item.start <= start < end <= item.end
        if not inside or not MARKER.fullmatch(text[start:end]):
            raise PackageError("citation_marker", path)
        markers.append((start, end))
    return item
