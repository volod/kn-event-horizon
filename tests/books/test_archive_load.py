"""Exercise the reviewed book source through the CLI, archive, and database rebuild."""

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
import sqlalchemy as sa
import yaml
from book_ocr.testing.scan_condition_pages import REPEATED, write_condition_package
from sqlalchemy.engine import RowMapping

from kn.archive import Archive
from kn.books.locators import parse_locator
from kn.engine.packages import runner as package_runner
from tests.books.conftest import PACKAGE_ENV, copy_package, invoke, projection, zip_of


@pytest.mark.heavy
def test_book_run_replays_offline_and_rebuilds(
    database: tuple[sa.Engine, Path],
    package_dir: Path,
    fixture_zip: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, source = database
    monkeypatch.setenv(PACKAGE_ENV, str(fixture_zip))
    run = invoke(caplog, "source", "run", str(source))
    assert (run["status"], run["record_count"], run["claim_count"]) == ("success", 5, 0)
    archive = Archive.configured()
    assert archive.verify()["captures"] == 1
    report = Path(run["report"])
    original = report.read_bytes()
    expected = _assert_fixture_projection(engine, archive, fixture_zip, original)
    items = invoke(caplog, "review", "list", "--domain", "space")["items"]
    assert {item["item_id"]: item["state"] for item in items} == {
        row["item_id"]: "open" for row in expected[1]
    }

    for location in (package_dir, zip_of(package_dir, tmp_path / "rebuilt.zip")):
        monkeypatch.setenv(PACKAGE_ENV, str(location))
        assert invoke(caplog, "source", "run", str(source))["status"] == "not_modified"
    assert archive.verify()["captures"] == 1

    monkeypatch.setenv(PACKAGE_ENV, str(tmp_path / "missing.zip"))
    with monkeypatch.context() as patch:
        patch.setenv("KN_RAW_ARCHIVE_DIR", "")
        invoke(caplog, "db", "rebuild")
    assert projection(engine) == ([], [])
    report.unlink()
    replay = ["source", "replay", str(source), "--archive-run-id", run["run_id"]]
    assert invoke(caplog, *replay)["status"] == "success"
    assert projection(engine) == expected
    assert report.read_bytes() == original
    assert invoke(caplog, *replay)["status"] == "skipped"

    report.unlink()
    invoke(caplog, "db", "rebuild")
    assert projection(engine) == expected
    assert report.read_bytes() == original
    monkeypatch.setenv(PACKAGE_ENV, str(fixture_zip))
    assert invoke(caplog, "source", "run", str(source))["status"] == "not_modified"

    _assert_tamper_refused(engine, expected, archive, caplog, replay)


def _assert_fixture_projection(
    engine: sa.Engine, archive: Archive, fixture_zip: Path, original: bytes
) -> tuple[list[RowMapping], list[RowMapping]]:
    capture = next(archive.iter_metadata())
    with BytesIO() as payload:
        archive.replay(capture.record_id, payload)
        with ZipFile(payload) as archived, ZipFile(fixture_zip) as original_zip:
            assert {name: archived.read(name) for name in archived.namelist()} == {
                name: original_zip.read(name) for name in original_zip.namelist()
            }
    expected = projection(engine)
    assert len(expected[0]) == 53 and len(expected[1]) == 7
    assert all(row["archive_record_id"] == capture.record_id for row in expected[0])
    assert all(
        row["locator_kind"] == "page" and row["rights"] == "local-only" for row in expected[0]
    )
    assert all(row["kind"] == "relation_candidate" for row in expected[1])
    document = json.loads(original)
    keys = {row["proposal_key"] for row in document["rows"]}
    assert len(keys) == len(document["rows"]) == 56
    assert {key for row in expected[1] for key in json.loads(row["candidates_json"])} == {
        row["proposal_key"] for row in document["rows"] if row["kind"] == "relation"
    }

    assert all(row["evidence_ids"] for row in document["rows"] if row["kind"] == "relation")
    return expected


def _assert_tamper_refused(
    engine: sa.Engine,
    expected: tuple[list[RowMapping], list[RowMapping]],
    archive: Archive,
    caplog: pytest.LogCaptureFixture,
    replay: list[str],
) -> None:
    blob = next(archive.root.rglob("*.blob"))
    blob.write_bytes(b"tampered")
    assert invoke(caplog, "source", "run", replay[2], code=1)["error"]["code"] == "E_RAW_ARCHIVE"
    assert invoke(caplog, *replay, code=1)["error"]["code"] == "E_RAW_ARCHIVE"
    assert invoke(caplog, "db", "rebuild", code=1)["error"]["code"] == "E_RAW_ARCHIVE"
    assert projection(engine) == expected


def test_book_run_refuses_manifest_members_without_committing(
    database: tuple[sa.Engine, Path],
    package_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, source = database
    missing = copy_package(package_dir, tmp_path / "missing")
    (missing / "ontology" / "graph.json").unlink()
    (package_dir / "extra.txt").write_text("extra", encoding="ascii")
    for location, reason in ((missing, "missing_member"), (package_dir, "unlisted_member")):
        monkeypatch.setenv(PACKAGE_ENV, str(location))
        error = invoke(caplog, "source", "run", str(source), code=1)["error"]
        assert (error["code"], error["reason"]) == ("E_PACKAGE", reason)
    assert not list(Archive.configured().root.rglob("*.blob"))
    assert projection(engine) == ([], [])


def test_scan_condition_survives_archive_replay(
    database: tuple[sa.Engine, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, source = database
    package = write_condition_package(tmp_path / "condition")
    monkeypatch.setenv(PACKAGE_ENV, str(package))
    run = invoke(caplog, "source", "run", str(source))
    assert run["status"] == "success"
    expected = projection(engine)
    assert expected[0]
    assert all(parse_locator(row["locator"]).page not in REPEATED for row in expected[0])
    report = Path(run["report"])
    original = report.read_bytes()
    copies = json.loads(original)["quality"]["scan_condition"]["duplicate_pages"]
    assert {row["pdf_page"]: row["first_pdf_page"] for row in copies} == REPEATED
    assert invoke(caplog, "source", "run", str(source))["status"] == "not_modified"

    report.unlink()
    invoke(caplog, "db", "rebuild")
    assert projection(engine) == expected
    assert report.read_bytes() == original


def test_book_retry_recovers_archived_input_after_a_report_write_failure(
    database: tuple[sa.Engine, Path],
    package_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, source = database
    copy_package(package_dir, tmp_path / "books" / "example")
    monkeypatch.setenv(PACKAGE_ENV, "")
    command = ("source", "run", str(source))

    def fail_publish(*args: object) -> None:
        raise OSError("fixture report failure")

    with monkeypatch.context() as patch:
        patch.setattr(package_runner, "publish_report", fail_publish)
        assert invoke(caplog, *command, code=1)["error"]["code"] == "E_INPUT"
    assert projection(engine) == ([], [])
    archive = Archive.configured()
    assert archive.verify()["captures"] == 1
    first = next(archive.iter_metadata())

    monkeypatch.setenv(PACKAGE_ENV, str(tmp_path / "gone.zip"))
    resumed = invoke(caplog, *command)
    assert (resumed["attempt"], resumed["archive_record_id"]) == (2, first.record_id)
    assert archive.verify()["captures"] == 1
    assert len(projection(engine)[0]) == 53

    monkeypatch.setenv(PACKAGE_ENV, str(package_dir))
    config = yaml.safe_load(source.read_text(encoding="ascii"))
    config["quality"]["expected_volume"]["max"] -= 1
    source.write_text(yaml.safe_dump(config), encoding="ascii")
    changed = invoke(caplog, *command)
    assert (changed["status"], changed["checkpoint_revision"]) == ("success", 2)
    assert archive.verify()["captures"] == 2
    expected = projection(engine)
    assert (len(expected[0]), len(expected[1])) == (106, 14)
    invoke(caplog, "db", "rebuild")
    assert projection(engine) == expected
