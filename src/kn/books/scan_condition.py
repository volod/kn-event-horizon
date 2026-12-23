"""Verify the package's condition record and the first-copy links it declares."""

from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from kn.books.contract import CORPUS_DIRECTORY
from kn.engine.packages.files import PackageError

Page = Annotated[int, Field(ge=1)]
PrintedPage = Annotated[int, Field(ge=0)]


class ScanDefect(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    kind: Literal[
        "duplicate",
        "missing-pages",
        "skipped-numbers",
        "missing-chapter",
        "unrecognized-chapter",
        "out-of-order",
        "repeated-folio",
        "heading-order",
        "blank",
        "dark",
        "partial",
        "turned",
    ]
    pdf_page: Page
    other_pdf_page: Page | None = None
    severity: Literal["info", "warning"]
    printed_first: PrintedPage | None = None
    printed_last: PrintedPage | None = None
    title: str = ""
    measure: str = ""
    section_before: str = ""
    section_after: str = ""


class ScanCondition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_id: Literal["book-ocr.scan-condition"]
    schema_version: Literal["2.0.0"]
    kind: Literal["book-ocr-scan-condition"]
    source_sha256: str
    document_citation: Annotated[str, Field(min_length=1)]
    page_count: Page
    licence: str
    counts: dict[str, int] = Field(default_factory=dict)
    defects: tuple[ScanDefect, ...] = Field(default_factory=tuple)

    @property
    def first_copies(self) -> dict[int, int]:
        return {
            row.pdf_page: row.other_pdf_page
            for row in self.defects
            if row.kind == "duplicate" and row.other_pdf_page is not None
        }


def member_path(source_sha256: str) -> str:
    return f"{CORPUS_DIRECTORY}scan-condition-{source_sha256}.json"


def read_scan_condition(
    data: bytes, source_sha256: str, page_count: object, licence: str
) -> ScanCondition:
    path = member_path(source_sha256)
    try:
        condition = ScanCondition.model_validate_json(data)
    except ValidationError:
        raise PackageError("member_shape", path) from None
    if (condition.source_sha256, condition.page_count) != (source_sha256, page_count):
        raise PackageError("scan_condition_source", path)
    if condition.licence != licence:
        raise PackageError("member_licence", path)
    if Counter(row.kind for row in condition.defects) != condition.counts:
        raise PackageError("scan_condition_counts", path)
    for defect in condition.defects:
        if max(defect.pdf_page, defect.other_pdf_page or 0) > condition.page_count:
            raise PackageError("scan_condition_page", path)
        if defect.kind in {"missing-pages", "missing-chapter"}:
            _check_printed_gap(defect, path)
    _check_first_copies(condition, path)
    return condition


def _check_first_copies(condition: ScanCondition, path: str) -> None:
    copies = condition.first_copies
    valid = all(first < repeat and first not in copies for repeat, first in copies.items())
    if not valid or len(copies) != condition.counts.get("duplicate", 0):
        raise PackageError("scan_condition_duplicate", path)


def _check_printed_gap(defect: ScanDefect, path: str) -> None:
    first, last = defect.printed_first, defect.printed_last
    if first is None or last is None or first > last:
        raise PackageError("scan_condition_gap", path)
    if defect.kind == "missing-chapter" and (first != last or not defect.title.strip()):
        raise PackageError("scan_condition_gap", path)
