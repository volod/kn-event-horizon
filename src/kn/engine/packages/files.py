"""Read a prefetched package from a directory or a ZIP without trusting its layout.

The reader names no dataset. It refuses what an unpacker must never follow: links, absolute and
parent paths, duplicate names, a path that is both a file and a folder, folder entries that carry
data, encrypted members, and packages over the declared file count or size. An empty folder entry,
as common ZIP writers add, holds no member. The snapshot identity covers the unpacked files, so a
directory and a ZIP of the same files have one identity.
"""

import hashlib
import stat
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from kn.contracts.loader import canonical

ZIP_SUFFIX = ".zip"
_ZIP_ENCRYPTED_FLAG = 0x1
_READ_CHUNK = 1 << 20


class PackageError(ValueError):
    """A value-free refusal with a stable reason code and the member it concerns."""

    def __init__(self, code: str, member: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.member = member

    def diagnostic(self) -> dict[str, str]:
        return {"reason": self.code, "member": self.member}


@dataclass(frozen=True, slots=True)
class PackageLimits:
    max_archive_bytes: int
    max_unpacked_bytes: int
    max_files: int

    @classmethod
    def from_profile(cls, package: dict[str, Any]) -> "PackageLimits":
        limits = package["limits"]
        return cls(limits["max_archive_bytes"], limits["max_unpacked_bytes"], limits["max_files"])


def read_package_files(path: Path, limits: PackageLimits) -> dict[str, bytes]:
    """Every member's bytes by its relative POSIX path, in path order."""
    if path.is_symlink():
        raise PackageError("package_link")
    if path.is_dir():
        files = _directory(path, limits)
    elif path.is_file() and path.suffix.lower() == ZIP_SUFFIX:
        files = _archive(path, limits)
    else:
        raise PackageError("package_location")
    return dict(sorted(files.items()))


def file_manifest(files: dict[str, bytes]) -> list[dict[str, str | int]]:
    return [
        {"path": name, "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}
        for name, data in sorted(files.items())
    ]


def snapshot_identity(files: dict[str, bytes]) -> str:
    """The same files give the same identity whether they arrived as a directory or a ZIP."""
    return hashlib.sha256(canonical(file_manifest(files)).encode()).hexdigest()


def _checked_name(name: str) -> str:
    if not name or name.startswith("/") or "\\" in name or "\x00" in name:
        raise PackageError("unsafe_path", ascii(name))
    pure = PurePosixPath(name)
    if (
        not pure.parts
        or ".." in pure.parts
        or pure.as_posix() != name
        or PureWindowsPath(name).drive
    ):
        raise PackageError("unsafe_path", ascii(name))
    return name


def _directory(root: Path, limits: PackageLimits) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    total = 0
    for item in sorted(root.rglob("*")):
        name = item.relative_to(root).as_posix()
        if item.is_symlink():
            raise PackageError("package_link", name)
        if item.is_dir():
            continue
        if not item.is_file():
            raise PackageError("special_file", name)
        if len(files) == limits.max_files:
            raise PackageError("too_many_files")
        remaining = limits.max_unpacked_bytes - total
        size = item.stat().st_size
        if size > remaining:
            raise PackageError("unpacked_size")
        with item.open("rb") as stream:
            data = stream.read(size + 1)
        if len(data) != size:
            raise PackageError("package_changed", name)
        total += len(data)
        files[_checked_name(name)] = data
    return files


def _archive(path: Path, limits: PackageLimits) -> dict[str, bytes]:
    if path.stat().st_size > limits.max_archive_bytes:
        raise PackageError("archive_size")
    try:
        with zipfile.ZipFile(path) as archive:
            return zip_members(archive, limits)
    except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error):
        raise PackageError("archive_invalid") from None


def zip_members(archive: zipfile.ZipFile, limits: PackageLimits) -> dict[str, bytes]:
    entries = archive.infolist()
    if len(entries) > limits.max_files:
        raise PackageError("too_many_files")
    if sum(entry.file_size for entry in entries) > limits.max_unpacked_bytes:
        raise PackageError("unpacked_size")
    members: dict[str, zipfile.ZipInfo] = {}
    folders: set[str] = set()
    for entry in entries:
        if entry.is_dir():
            folders.add(_checked_folder(entry))
            continue
        name = _checked_entry(entry)
        if name in members:
            raise PackageError("duplicate_name", ascii(name))
        members[name] = entry
    if collided := sorted(folders & members.keys()):
        raise PackageError("path_collision", ascii(collided[0]))
    for name in (*members, *folders):
        if any(parent.as_posix() in members for parent in PurePosixPath(name).parents):
            raise PackageError("path_collision", ascii(name))
    return {name: _bounded(archive, entry) for name, entry in members.items()}


def _checked_folder(entry: zipfile.ZipInfo) -> str:
    """An empty folder entry names a folder; one with data or another file type is refused."""
    name = entry.orig_filename
    mode = stat.S_IFMT(entry.external_attr >> 16)
    if mode == stat.S_IFLNK:
        raise PackageError("package_link", ascii(name))
    if entry.file_size or entry.flag_bits & _ZIP_ENCRYPTED_FLAG or mode not in {0, stat.S_IFDIR}:
        raise PackageError("directory_entry", ascii(name))
    return _checked_name(name.removesuffix("/"))


def _checked_entry(entry: zipfile.ZipInfo) -> str:
    name = entry.orig_filename
    if entry.flag_bits & _ZIP_ENCRYPTED_FLAG:
        raise PackageError("encrypted_member", ascii(name))
    if entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
        raise PackageError("compression_method", ascii(name))
    mode = stat.S_IFMT(entry.external_attr >> 16)
    if mode == stat.S_IFLNK:
        raise PackageError("package_link", ascii(name))
    if mode not in {0, stat.S_IFREG}:
        raise PackageError("special_file", ascii(name))
    return _checked_name(name)


def _bounded(archive: zipfile.ZipFile, entry: zipfile.ZipInfo) -> bytes:
    """Read no more than the declared size, so a lying header cannot inflate a member."""
    chunks: list[bytes] = []
    remaining = entry.file_size
    with archive.open(entry) as stream:
        while chunk := stream.read(min(_READ_CHUNK, remaining + 1)):
            remaining -= len(chunk)
            if remaining < 0:
                raise PackageError("unpacked_size", entry.filename)
            chunks.append(chunk)
    if remaining:
        raise PackageError("archive_invalid", ascii(entry.filename))
    return b"".join(chunks)
