"""Even without a database, only a package that the journal accepts may enter the archive."""

from pathlib import Path

import pytest

from kn.archive import Archive
from kn.identity.journal import Journal
from kn.identity.matching.ingest import record
from kn.identity.matching.observe import Observation, Reading
from kn.identity.model import SourceKey
from kn.identity.profiles import load_profiles
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.import_model import IDENTITY_AT
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import OTHER_PART, stated
from tests.interchange.test_foreign_references import _manufacturer, _part, _record, _sealed
from tests.sample_keys import archive_id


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


def test_a_disconnected_import_records_no_question(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A local organization has the tax ID, so the match could be offered with a database."""
    data = tmp_path / "data"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    name = stated("organization.name", "added", value="Example Instruments")
    maker = _record("object-organization.json", name)
    readings = tuple(
        Reading(field_id=item["field_id"], value=item["normalized"])
        for item in maker["identity_attributes"]
    )
    local = Observation(
        record=SourceKey(source="fixture:local", key="maker"),
        version="1",
        observed_at=IDENTITY_AT,
        attributes=readings,
    )
    journal = Journal(data)
    with journal.locked() as locked:
        profile = load_profiles(discover_project_root())["core.organization"]
        record(locked, profile, local, actor="fixture", evidence=archive_id("maker"))
    before = journal.path.read_bytes()
    with pytest.raises(InterchangeError, match=r"identity needs review$"):
        importer.import_bytes(_sealed(maker), data, producer="this-host")
    assert journal.path.read_bytes() == before
    assert not (tmp_path / "archive").exists()
