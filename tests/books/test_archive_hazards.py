"""Planted hazards through `kn source run`: refused before commit, or archived as a new capture."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.books import verification
from tests.books.conftest import (
    PACKAGE_ENV,
    invoke,
    projection,
    rewrite_member,
    with_reviewed_label,
)

CRAFT = "space.audit.Spacecraft"


def test_a_reviewed_vocabulary_change_archives_a_new_classification(
    database: tuple[sa.Engine, Path],
    fixture_zip: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, source = database
    monkeypatch.setenv(PACKAGE_ENV, str(fixture_zip))
    command = ("source", "run", str(source))
    first = invoke(caplog, *command)
    reviewed = with_reviewed_label(verification.reviewed_snapshot(), CRAFT, "Spacecraft")
    monkeypatch.setattr(verification, "reviewed_snapshot", lambda: reviewed)

    changed = invoke(caplog, *command)
    assert (changed["status"], changed["checkpoint_revision"]) == ("success", 2)
    assert changed["archive_record_id"] != first["archive_record_id"]
    rows = json.loads(Path(changed["report"]).read_bytes())["rows"]
    craft = next(row for row in rows if row["kind"] == "concept" and row["label"] == "Spacecraft")
    assert craft["status"] == "needs_mapping"
    assert CRAFT in craft["reason"]
    assert invoke(caplog, *command)["status"] == "not_modified"


def _float_offset(package: Path) -> str:
    member = "ontology/ontology.json"
    record = json.loads((package / member).read_bytes())
    item = next(concept for concept in record["concepts"] if concept["evidence"])["evidence"][0]
    item["char_start"] = float(item["char_start"])
    rewrite_member(package, member, json.dumps(record).encode())
    return member


def _no_language(package: Path) -> str:
    member = "manifest.json"
    manifest = json.loads((package / member).read_bytes())
    del manifest["language"]
    (package / member).write_text(json.dumps(manifest), encoding="utf-8")
    return member


@pytest.mark.parametrize("plant", [_float_offset, _no_language])
def test_a_hazard_that_load_would_meet_is_refused_before_commit(
    database: tuple[sa.Engine, Path],
    package_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    plant: Callable[[Path], str],
) -> None:
    engine, source = database
    member = plant(package_dir)
    monkeypatch.setenv(PACKAGE_ENV, str(package_dir))

    error = invoke(caplog, "source", "run", str(source), code=1)["error"]
    assert (error["code"], error["reason"], error["member"]) == (
        "E_PACKAGE",
        "member_shape",
        member,
    )
    assert not list(Archive.configured().root.rglob("*.blob"))
    assert projection(engine) == ([], [])
