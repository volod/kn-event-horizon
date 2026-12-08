"""The shared package reader refuses what an unpacker must never follow."""

import stat
import warnings
import zipfile
from pathlib import Path

import pytest

from kn.engine.packages.files import (
    PackageError,
    PackageLimits,
    read_package_files,
    snapshot_identity,
)

LIMITS = PackageLimits(max_archive_bytes=1 << 20, max_unpacked_bytes=1 << 20, max_files=10)


def _zip(path: Path, entries: list[tuple[zipfile.ZipInfo | str, bytes]]) -> Path:
    with warnings.catch_warnings(), zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        # A duplicate name is the hostile input under test, not a writer mistake.
        warnings.simplefilter("ignore", UserWarning)
        for name, data in entries:
            archive.writestr(name, data)
    return path


def _link(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name)
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    return info


def test_a_directory_and_its_zip_have_one_identity(tmp_path: Path) -> None:
    directory = tmp_path / "package"
    (directory / "nested").mkdir(parents=True)
    (directory / "a.json").write_bytes(b"{}")
    (directory / "nested/b.txt").write_bytes(b"b")
    archive = _zip(tmp_path / "p.zip", [("nested/b.txt", b"b"), ("a.json", b"{}")])
    files = read_package_files(directory, LIMITS)
    assert list(files) == ["a.json", "nested/b.txt"]
    assert snapshot_identity(files) == snapshot_identity(read_package_files(archive, LIMITS))


def test_a_zip_with_directory_entries_has_the_directory_identity(tmp_path: Path) -> None:
    """Common ZIP writers add an empty entry per folder; it holds no member."""
    directory = tmp_path / "package"
    (directory / "nested").mkdir(parents=True)
    (directory / "a.json").write_bytes(b"{}")
    (directory / "nested/b.txt").write_bytes(b"b")
    entries: list[tuple[zipfile.ZipInfo | str, bytes]] = [
        ("nested/", b""),
        ("nested/b.txt", b"b"),
        ("a.json", b"{}"),
    ]
    files = read_package_files(_zip(tmp_path / "p.zip", entries), LIMITS)
    assert list(files) == ["a.json", "nested/b.txt"]
    assert snapshot_identity(files) == snapshot_identity(read_package_files(directory, LIMITS))


@pytest.mark.parametrize(
    ("entries", "reason"),
    [
        ([("../escape.json", b"{}")], "unsafe_path"),
        ([("/absolute.json", b"{}")], "unsafe_path"),
        ([("C:/absolute.json", b"{}")], "unsafe_path"),
        ([(".", b"{}")], "unsafe_path"),
        ([("dir\\file.json", b"{}")], "unsafe_path"),
        ([(_link("link"), b"target")], "package_link"),
        ([(zipfile.ZipInfo("folder/"), b"data")], "directory_entry"),
        ([(_link("folder/"), b"")], "package_link"),
        ([("a.json/", b""), ("a.json", b"1")], "path_collision"),
        ([("a.json", b"1"), ("a.json/b/", b"")], "path_collision"),
        ([("../up/", b"")], "unsafe_path"),
        ([("a.json", b"1"), ("a.json", b"2")], "duplicate_name"),
        ([("a.json/child", b"1"), ("a.json", b"2")], "path_collision"),
        ([(f"f{index}", b"") for index in range(11)], "too_many_files"),
        ([("big", b"x" * ((1 << 20) + 1))], "unpacked_size"),
    ],
)
def test_hostile_archives_are_refused(
    tmp_path: Path, entries: list[tuple[zipfile.ZipInfo | str, bytes]], reason: str
) -> None:
    archive = _zip(tmp_path / "hostile.zip", entries)
    with pytest.raises(PackageError) as error:
        read_package_files(archive, LIMITS)
    assert error.value.code == reason


def test_an_oversized_archive_and_a_non_zip_are_refused(tmp_path: Path) -> None:
    archive = _zip(tmp_path / "p.zip", [("a", b"a" * 64)])
    with pytest.raises(PackageError, match="archive_size"):
        read_package_files(archive, PackageLimits(10, 1 << 20, 10))
    (tmp_path / "broken.zip").write_bytes(b"not a zip")
    with pytest.raises(PackageError, match="archive_invalid"):
        read_package_files(tmp_path / "broken.zip", LIMITS)
    (tmp_path / "file.tar").write_bytes(b"")
    with pytest.raises(PackageError, match="package_location"):
        read_package_files(tmp_path / "file.tar", LIMITS)


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_compression_must_support_bounded_reads(tmp_path: Path, method: int) -> None:
    path = tmp_path / "compressed.zip"
    with zipfile.ZipFile(path, "w", compression=method) as archive:
        archive.writestr("a.json", b"{}")
    with pytest.raises(PackageError, match="compression_method"):
        read_package_files(path, LIMITS)


def test_a_directory_with_a_link_is_refused(tmp_path: Path) -> None:
    directory = tmp_path / "package"
    directory.mkdir()
    (directory / "a.json").write_bytes(b"{}")
    (directory / "link").symlink_to(directory / "a.json")
    with pytest.raises(PackageError, match="package_link"):
        read_package_files(directory, LIMITS)
    (tmp_path / "alias").symlink_to(directory)
    with pytest.raises(PackageError, match="package_link"):
        read_package_files(tmp_path / "alias", LIMITS)


def test_a_directory_member_is_bounded_at_its_observed_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    member = tmp_path / "a.json"
    member.write_bytes(b"{}")
    with pytest.raises(PackageError, match="unpacked_size"):
        read_package_files(tmp_path, PackageLimits(10, 1, 10))

    original_open = Path.open

    def grow_before_read(path: Path, mode: str):
        if path == member and mode == "rb":
            with original_open(path, "ab") as writer:
                writer.write(b"changed")
        return original_open(path, mode)

    monkeypatch.setattr(Path, "open", grow_before_read)
    with pytest.raises(PackageError, match="package_changed"):
        read_package_files(tmp_path, LIMITS)
