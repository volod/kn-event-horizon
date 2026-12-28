"""Even without a database, only a package that the journal accepts may enter the archive."""

from pathlib import Path

import pytest

from kn.archive import Archive
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from tests.interchange.builders import OTHER_PART
from tests.interchange.test_foreign_references import _manufacturer, _part, _record, _sealed


def test_a_disconnected_import_keeps_only_an_accepted_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    archive = tmp_path / "archive"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    maker = _record("object-organization.json")
    first = _part(_manufacturer()) | {"identifiers": []}
    second = first | {"kn_id": OTHER_PART}
    with pytest.raises(InterchangeError, match="identity needs review"):
        importer.import_bytes(_sealed(maker, first, second), data, producer="this-host")
    assert not archive.exists() and not data.exists()
    with pytest.raises(ValueError, match="KN_DATABASE_URL"):
        importer.import_bytes(_sealed(maker, first), data, producer="this-host")
    assert len(list(Archive.configured().iter_metadata())) == 1
    assert not data.exists()
