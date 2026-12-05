"""A second dataset exercises the common package rules independently of its parser."""

from pathlib import Path

import pytest

from kn.engine.packages.files import PackageError, PackageLimits, read_package_files
from kn.engine.packages.layout import PackageLayout, csv_rows
from kn.engine.packages.profile import PackageProfile

FIXTURE = Path(__file__).parent / "fixtures" / "prefetched"
PACKAGE = {
    "location_env": "KN_FIXTURE_PACKAGE",
    "default_directory": "gauges",
    "dataset_contract": {"id": "kn.space.gauges", "version": "1.0.0"},
    "expected_files": [
        {"path": "data/gauges.csv", "headers": ["id", "label", "height"]},
        {"path": "readme.txt"},
    ],
    "csv_dialect": {"encoding": "utf-8", "delimiter": ";", "quotechar": '"'},
    "limits": {"max_archive_bytes": 4096, "max_unpacked_bytes": 4096, "max_files": 8},
}


@pytest.fixture
def layout() -> PackageLayout:
    config = {
        "identity": {"source_id": "space:fixture-gauges"},
        "access": {"method": "bulk_file", "package": PACKAGE},
        "parse": {"entry_point": "kn.domains.space.gauges:adapter"},
        "raw": {"format": "blob", "retention_days": 30},
        "cursor": {"strategy": "snapshot_hash"},
        "approval": {"state": "enabled"},
    }
    return PackageProfile.from_config(config).layout


def test_declared_dialect_preserves_cells(layout: PackageLayout) -> None:
    files = read_package_files(FIXTURE, PackageLimits.from_profile(PACKAGE))
    layout.validate_files(files)
    assert layout.csv_dialect is not None
    assert list(csv_rows(files["data/gauges.csv"], layout.csv_dialect, "data/gauges.csv")) == [
        (2, {"id": "A", "label": "=1+2; literal", "height": "1.20"}),
        (3, {"id": "B", "label": "", "height": "0"}),
    ]


@pytest.mark.parametrize(
    ("files", "reason"),
    [
        ({"readme.txt": b""}, "missing_member"),
        (
            {"readme.txt": b"", "surprise.txt": b"", "data/gauges.csv": b"id;label;height\n"},
            "unexpected_member",
        ),
        ({"readme.txt": b"", "data/gauges.csv": b"id;height;label\n"}, "csv_headers"),
    ],
)
def test_invalid_layout_is_refused(
    layout: PackageLayout, files: dict[str, bytes], reason: str
) -> None:
    with pytest.raises(PackageError, match=reason):
        layout.validate_files(files)
