"""An import refuses an instant outside the calendar before it archives the package."""

from pathlib import Path

import pytest

from kn.interchange import InterchangeError
from kn.interchange.importer import import_package
from tests.instants import OUTSIDE
from tests.interchange.test_instants import DOCUMENTS, _places, _sealed, _with


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_package_outside_the_calendar_is_refused_before_the_archive(
    value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    record = DOCUMENTS["object-manufacturer-part.json"][1]
    place = next(path for path in _places(record) if path[-1] == "fetched_at")
    path = tmp_path / "package.zip"
    path.write_bytes(_sealed(_with(record, place, value)))
    with pytest.raises(InterchangeError, match="explicit offset"):
        import_package(path, tmp_path / "data")
    assert [item.name for item in tmp_path.iterdir()] == ["package.zip"]
