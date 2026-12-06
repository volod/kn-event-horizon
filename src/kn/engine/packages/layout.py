"""Validate the reviewed member list and decode CSV without interpreting cell contents."""

import csv
import io
from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from kn.engine.packages.files import PackageError


class CsvDialect(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    encoding: Literal["utf-8", "utf-8-sig"]
    delimiter: Annotated[str, Field(min_length=1, max_length=1, pattern=r"[^\r\n\x00]")]
    quotechar: Annotated[str, Field(min_length=1, max_length=1, pattern=r"[^\r\n\x00]")]


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str
    headers: tuple[str, ...] = ()
    required: bool = True


class PackageLayout(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_files: tuple[Member, ...]
    csv_dialect: CsvDialect | None = None
    additional_files: Literal["forbid", "parser"]

    def validate_files(self, files: dict[str, bytes]) -> None:
        declared = {member.path for member in self.expected_files}
        for member in self.expected_files:
            if member.path not in files:
                if member.required:
                    raise PackageError("missing_member", member.path)
            elif member.headers:
                self._validate_header(files[member.path], member)
        extra = files.keys() - declared
        if self.additional_files == "forbid" and extra:
            raise PackageError("unexpected_member", ascii(min(extra)))

    def _validate_header(self, data: bytes, member: Member) -> None:
        if self.csv_dialect is None:
            raise PackageError("csv_dialect")
        reader = _reader(data, self.csv_dialect, member.path)
        if _headers(reader, member.path) != member.headers:
            raise PackageError("csv_headers", member.path)


def _reader(data: bytes, dialect: CsvDialect, member: str) -> csv.DictReader[str]:
    try:
        text = data.decode(dialect.encoding)
    except UnicodeError:
        raise PackageError("csv_encoding", member) from None
    return csv.DictReader(
        io.StringIO(text, newline=""),
        delimiter=dialect.delimiter,
        quotechar=dialect.quotechar,
        strict=True,
    )


def _headers(reader: csv.DictReader[str], member: str) -> tuple[str, ...]:
    try:
        return tuple(reader.fieldnames or ())
    except csv.Error:
        raise PackageError("csv_headers", member) from None


def csv_rows(
    data: bytes, dialect: CsvDialect, member: str, headers: tuple[str, ...] | None = None
) -> Iterator[tuple[int, dict[str, str]]]:
    reader = _reader(data, dialect, member)
    actual = _headers(reader, member)
    if not actual or len(set(actual)) != len(actual) or (headers is not None and actual != headers):
        raise PackageError("csv_headers", member)
    try:
        for line, raw in enumerate(reader, start=2):
            if None in raw or any(value is None for value in raw.values()):
                raise PackageError("csv_row_width", member)
            yield line, raw
    except csv.Error:
        raise PackageError("csv_syntax", member) from None
