"""The book-ocr fixture package from the pinned release and an enabled book source around it.

The package is synthetic: the planted six-page ontology book that book-ocr ships in
`book_ocr.testing`. No real book is read or committed.
"""

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml
from book_ocr.testing.knowledge_package import write_fixture_package

TEMPLATE = Path(__file__).parents[2] / "docs/guide/templates/book-source.yaml"
MANIFEST = "manifest.json"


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


def zip_of(directory: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w") as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(directory).as_posix())
    return target


def copy_package(package: Path, target: Path) -> Path:
    shutil.copytree(package, target)
    return target
