"""Read a package ZIP and check its frame: members, hashes and record counts.

The frame is the same for every supported contract version: a manifest, a loss
report, and one JSON Lines file per listed class. The ZIP reader is the hardened prefetched
package reader, with limits sized for an interchange package.
"""

import hashlib
import io
import zipfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import parse_json
from kn.engine.packages.files import PackageError, PackageLimits
from kn.engine.packages.files import zip_members as read_zip_members
from kn.interchange.errors import InterchangeError, problem

MANIFEST_NAME = "manifest.json"
LOSS_NAME = "loss-report.json"
# One file per class plus the manifest and the loss report. Contract 0.1.0 has 11 classes.
MAX_PACKAGE_FILES = 256
# Validation holds every member in memory, so the declared unpacked size is bounded.
MAX_UNPACKED_BYTES = 1 << 30
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)
_FILE_MODE = 0o644 << 16
_OVERSIZED = frozenset({"archive_size", "too_many_files", "unpacked_size"})
_INCOMPLETE = "refuse an incomplete package"
_LISTED_ONCE = "list each package file once"


@dataclass(frozen=True)
class PackageFrame:
    """A package whose members, hashes and counts agree with its manifest."""

    manifest: dict[str, Any]
    loss_report: dict[str, Any]
    files: tuple[tuple[dict[str, Any], tuple[bytes, ...]], ...]

    def lines(self) -> tuple[bytes, ...]:
        """Every record line, in manifest file order."""
        return tuple(line for _entry, lines in self.files for line in lines)


def read_file(path: Path) -> bytes:
    """Package bytes from a regular file. A link or an oversized file is refused."""
    if path.is_symlink() or not path.is_file():
        raise InterchangeError([problem((), "package", "read a package file")])
    if path.stat().st_size > MAX_UNPACKED_BYTES:
        raise InterchangeError([problem((), "package", "refuse an oversized package")])
    return path.read_bytes()


def read_members(payload: bytes) -> dict[str, bytes]:
    """Member bytes by name. Links, traversal, duplicates and oversized members are refused."""
    limits = PackageLimits(MAX_UNPACKED_BYTES, MAX_UNPACKED_BYTES, MAX_PACKAGE_FILES)
    if len(payload) > limits.max_archive_bytes:
        raise InterchangeError([problem((), "package", "refuse an oversized package")])
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            return read_zip_members(archive, limits)
    except PackageError as error:
        raise InterchangeError([_package_problem(error.code)]) from None
    except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error, ValueError):
        raise InterchangeError([problem((), "package", _INCOMPLETE)]) from None


def zip_members(members: dict[str, bytes]) -> bytes:
    """Deterministic stored ZIP. Names are sorted and timestamps are fixed."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in sorted(members):
            info = zipfile.ZipInfo(filename=name, date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = _FILE_MODE
            archive.writestr(info, members[name])
    return buffer.getvalue()


def read_frame(payload: bytes) -> PackageFrame:
    """Check the frame of any contract version before a record is read."""
    members = read_members(payload)
    if MANIFEST_NAME not in members or LOSS_NAME not in members:
        raise InterchangeError([problem((), "package", "require a manifest and a loss report")])
    manifest = parse_object(members[MANIFEST_NAME])
    loss = members[LOSS_NAME]
    if hashlib.sha256(loss).hexdigest() != manifest.get("loss_report_sha256"):
        raise InterchangeError(
            [problem(("loss_report_sha256",), "manifest", "hash the loss report")]
        )
    entries = _entries(manifest)
    if set(members) != {MANIFEST_NAME, LOSS_NAME, *(entry["path"] for entry in entries)}:
        raise InterchangeError([problem(("files",), "manifest", _LISTED_ONCE)])
    files = tuple((entry, _lines(entry, members[entry["path"]])) for entry in entries)
    return PackageFrame(manifest, parse_object(loss), files)


def unique_objects(records: Iterable[dict[str, Any]]) -> None:
    """An object appears once for each of its classes. Observations of one subject may repeat."""
    seen: set[tuple[str, object]] = set()
    stated: dict[str, tuple[object, object]] = {}
    for record in records:
        kn_id = record.get("kn_id")
        if "lifecycle" not in record or not isinstance(kn_id, str):
            continue
        if (kn_id, record.get("class")) in seen:
            raise InterchangeError(
                [problem(("kn_id",), "duplicate", "list each object once for each class")]
            )
        seen.add((kn_id, record.get("class")))
        same = (record["lifecycle"], record.get("classes"))
        if stated.setdefault(kn_id, same) != same:
            raise InterchangeError(
                [
                    problem(
                        ("classes",),
                        "reference",
                        "state one lifecycle and class list for an object",
                    )
                ]
            )


def parse_object(data: bytes) -> dict[str, Any]:
    """One strict UTF-8 JSON object. Duplicate keys, NUL and deep nesting are refused."""
    try:
        return parse_json(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise InterchangeError([problem((), "package", "use UTF-8 JSON")]) from None
    except ContractError as error:
        if error.rule == "type":
            raise InterchangeError([problem((), "type", "use a JSON object")]) from None
        if error.rule == "syntax":
            raise InterchangeError([problem((), "package", "use UTF-8 JSON")]) from None
        raise InterchangeError([problem((), error.rule, error.hint)]) from None


def _entries(manifest: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    files = manifest.get("files")
    if not isinstance(files, list):
        raise InterchangeError([problem(("files",), "manifest", "list package files")])
    entries: list[dict[str, Any]] = []
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise InterchangeError([problem(("files",), "manifest", "use a file entry")])
        entries.append(item)
    if len({entry["path"] for entry in entries}) != len(entries):
        raise InterchangeError([problem(("files",), "manifest", _LISTED_ONCE)])
    return tuple(entries)


def _lines(entry: dict[str, Any], data: bytes) -> tuple[bytes, ...]:
    if hashlib.sha256(data).hexdigest() != entry.get("sha256"):
        raise InterchangeError([problem(("files",), "manifest", "hash each package file")])
    lines = tuple(data.split(b"\n"))
    if lines and not lines[-1]:
        lines = lines[:-1]
    if any(not line.strip() for line in lines):
        raise InterchangeError([problem(("files",), "manifest", "omit blank record lines")])
    count = entry.get("count")
    if type(count) is not int or count != len(lines):
        raise InterchangeError([problem(("counts", "records"), "manifest", "count the records")])
    return lines


def _package_problem(code: str) -> ContractError:
    if code in _OVERSIZED:
        return problem((), "package", "refuse an oversized package")
    if code == "duplicate_name":
        return problem(("files",), "manifest", _LISTED_ONCE)
    if code == "archive_invalid":
        return problem((), "package", _INCOMPLETE)
    return problem(("files",), "manifest", "use a relative path without traversal")
