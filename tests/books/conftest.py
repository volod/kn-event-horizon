"""The book-ocr fixture package from the pinned release and an enabled book source around it.

The package is synthetic: the planted six-page ontology book that book-ocr ships in
`book_ocr.testing`. No real book is read or committed. The `database` fixture enables that source
in a disposable PostgreSQL database and archive for the CLI tests.
"""

import hashlib
import json
import logging
import shutil
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
import yaml
from book_ocr.contracts import keys
from book_ocr.testing.knowledge_package import write_fixture_package
from sqlalchemy.engine import RowMapping

from kn import operations
from kn.books import import_book_package
from kn.cli import main
from kn.engine import runner
from kn.engine.packages.files import PackageError
from kn.evidence.store import evidence_tables
from kn.review import operator as review_operator
from kn.review.store import decision_table
from kn.sources.config import evidence as config_evidence
from tests.sources.lifecycle_support import stage_profile, stage_registry

TEMPLATE = Path(__file__).parents[2] / "docs/guide/templates/book-source.yaml"
MANIFEST = "manifest.json"
SOURCE = "space:book-example"
PACKAGE_ENV = "KN_BOOK_EXAMPLE_PACKAGE"


@pytest.fixture(scope="session")
def fixture_zip(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_fixture_package(tmp_path_factory.mktemp("book"), licence="local-only")


@pytest.fixture
def package_dir(fixture_zip: Path, tmp_path: Path) -> Path:
    """A writable directory copy of the fixture package."""
    target = tmp_path / "package"
    with zipfile.ZipFile(fixture_zip) as archive:
        archive.extractall(target)
    return target


def write_source(directory: Path, **changes: object) -> Path:
    """The operator template, enabled with passing local evidence; `changes` edit its blocks."""
    config = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    config["approval"] = {
        "state": "enabled",
        "approver": "fixture-approver",
        "reference": "fixture-book-1",
    }
    config["verification"] = {"fixtures": ["fixture.json"], "test_report": "suite.xml"}
    for path, value in changes.items():
        block, _, name = path.partition("__")
        if name:
            config[block][name] = value
        else:
            config[block] = value
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "fixture.json").write_text("{}\n", encoding="ascii")
    (directory / "suite.xml").write_text(
        '<testsuite tests="1"><testcase name="book"/></testsuite>\n', encoding="ascii"
    )
    source = directory / "book.yaml"
    source.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return source


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return write_source(tmp_path / "source")


def rewrite_member(package: Path, member: str, data: bytes) -> None:
    """Change a member and keep the manifest consistent, as a hostile but careful writer would."""
    (package / member).write_bytes(data)
    manifest = json.loads((package / MANIFEST).read_bytes())
    for item in manifest["members"]:
        if item["path"] == member:
            item["sha256"] = hashlib.sha256(data).hexdigest()
            item["size_bytes"] = len(data)
    (package / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")


def rewrite_document(package: Path, member: str, data: bytes) -> None:
    """Change a document and rederive the keys of its revision and publication, as its writer would.

    The document must have one publication, which has no predecessor.
    """
    rewrite_member(package, member, data)
    history = json.loads((package / history_member(package)).read_bytes())
    old = next(row for row in history["publications"] if row["revision"] == Path(member).stem)
    digest = hashlib.sha256(data).hexdigest()
    revision = keys.revision_identity(old["document"], digest).text
    publication = keys.publication_identity(
        old["document"], history["history_id"], revision, None
    ).text

    def restate(record: dict[str, Any]) -> None:
        row = next(item for item in record["publications"] if item["revision"] == old["revision"])
        row["text_sha256"] = digest

    edit_json(package, history_member(package), restate)
    rename_document(package, old["revision"], revision)
    replace_key(package, old["publication"], publication)


def rename_document(package: Path, old: str, new: str) -> None:
    """Give a document revision another key in every file name and every record."""
    for path in sorted(package.glob(f"corpus/{old}.*")):
        path.rename(path.with_name(path.name.replace(old, new)))
    replace_key(package, old, new)


def replace_key(package: Path, old: str, new: str) -> None:
    """Replace a key in every JSON record, with the manifest last because it lists the digests."""
    manifest = package / MANIFEST
    manifest.write_text(manifest.read_text("utf-8").replace(old, new), encoding="utf-8")
    for path in sorted(package.rglob("*.json")):
        text = path.read_text("utf-8")
        if path != manifest and old in text:
            member = path.relative_to(package).as_posix()
            rewrite_member(package, member, text.replace(old, new).encode())


def history_member(package: Path) -> str:
    path = next(package.glob("corpus/publication-history-*.json"))
    return path.relative_to(package).as_posix()


def zip_of(directory: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w") as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(directory).as_posix())
    return target


def copy_package(package: Path, target: Path) -> Path:
    shutil.copytree(package, target)
    return target


def edit_json(package: Path, member: str, change: Callable[[dict[str, Any]], None]) -> None:
    """Change a JSON member in place and keep the manifest consistent."""
    record = json.loads((package / member).read_bytes())
    change(record)
    rewrite_member(package, member, json.dumps(record).encode())


def refusal(package: Path, source: Path, tmp_path: Path) -> tuple[str, str]:
    """The staged import's refusal reason and member; nothing is written."""
    data = tmp_path / "data"
    with pytest.raises(PackageError) as error:
        import_book_package(package, source, data)
    assert not data.exists()
    return error.value.code, error.value.member


def first_sidecar(package: Path) -> str:
    return sorted(
        path.relative_to(package).as_posix() for path in package.glob("corpus/*.citations.json")
    )[0]


def with_reviewed_label(snapshot: dict[str, Any], term_id: str, label: str) -> dict[str, Any]:
    """The reviewed vocabulary snapshot with one more concept and its English label."""
    concept = {**snapshot["concepts"][0], "id": term_id}
    return {
        **snapshot,
        "concepts": [*snapshot["concepts"], concept],
        "labels": [*snapshot["labels"], {"term_id": term_id, "label": label, "language": "en"}],
    }


@pytest.fixture
def database(
    committed_engine: sa.Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> Iterator[tuple[sa.Engine, Path]]:
    registry = stage_registry(tmp_path, monkeypatch)
    stage_profile(tmp_path)
    monkeypatch.setattr(config_evidence, "discover_project_root", lambda _: tmp_path)
    source = write_source(
        tmp_path / "source",
        verification={"fixtures": ["source/fixture.json"], "test_report": "source/suite.xml"},
    )
    config = yaml.safe_load(registry.read_text(encoding="ascii"))
    config["registrations"].append(
        {
            "source_id": SOURCE,
            "label": "Fixture book",
            "priority": "P2",
            "cadence": "on demand",
            "approver": "fixture-approver",
            "reference": "register-book",
            "date": "2026-11-23",
        }
    )
    for state in ("investigating", "approved", "enabled"):
        config["decisions"].append(
            {
                "source_id": SOURCE,
                "state": state,
                "approver": "fixture-approver",
                "reference": "fixture-book-1" if state == "enabled" else f"book-{state}",
                "date": "2026-11-26",
                **({"profile": "source/book.yaml"} if state == "enabled" else {}),
            }
        )
    registry.write_text(yaml.safe_dump(config), encoding="ascii")
    engine = committed_engine
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setattr(runner, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setattr(review_operator, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", "")
    invoke(caplog, "db", "rebuild")
    yield engine, source


def invoke(caplog: pytest.LogCaptureFixture, *args: str, code: int = 0) -> dict[str, Any]:
    caplog.set_level(logging.INFO, logger="kn.operator")
    assert main(["--json", *args]) == code, caplog.records[-1].message
    return json.loads(caplog.records[-1].message)


def projection(engine: sa.Engine) -> tuple[list[RowMapping], list[RowMapping]]:
    """Evidence and review items; a book never writes a fact, a decision, or a verification."""
    tables = evidence_tables()
    empty = [tables[name] for name in ("claims", "relation_assertions", "canonical_facts")]
    empty += [tables["review_decisions"], decision_table()]
    with engine.connect() as connection:
        for table in empty:
            assert connection.scalar(sa.select(sa.func.count()).select_from(table)) == 0
        return (
            _rows(connection, tables["evidence_records"], "evidence_id"),
            _rows(connection, tables["review_items"], "item_id"),
        )


def _rows(connection: sa.Connection, table: sa.Table, key: str) -> list[RowMapping]:
    return list(connection.execute(sa.select(table).order_by(table.c[key])).mappings())
