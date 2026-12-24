"""The local-only tests chosen for a change, over a small project and this repository."""

import os
import subprocess
from pathlib import Path

import pytest

from kn.quality.affected_tests import ALL, Scope, changed_paths, main, scope
from kn.quality.project_root import discover_project_root
from tests.quality.test_plan_diff import GIT_IDENTITY

NOTHING = Scope((), ())
STORAGE_TEST = "tests/integration/test_storage.py"
SUPPLY_TEST = "tests/integration/test_supply.py"
FIXTURE_TEST = "tests/books/test_import.py"
UNIT_TEST = "tests/supply/test_model.py"
FILES = {
    "tests/conftest.py": "from tests.integration import harness\n",
    "tests/integration/harness.py": "import kn.operations\n",
    "tests/integration/support.py": "from kn.identity import store\n",
    STORAGE_TEST: "from tests.integration import support\n\n@pytest.mark.heavy\ndef test_a(): ...\n",
    SUPPLY_TEST: "import kn.supply.store\nfrom kn.quality.project_root import discover\n",
    "tests/books/conftest.py": "import kn.books\n\ndef book(integration_database): ...\n",
    FIXTURE_TEST: "def test_b(book): ...\n",
    UNIT_TEST: "from kn.supply import model\n",
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for name, text in FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("docs/impl/plan.md", NOTHING),
        ("AGENTS.md", NOTHING),
        # Through a test helper, and heavy because the package stores data.
        ("src/kn/identity/state.py", Scope((STORAGE_TEST,), (STORAGE_TEST,))),
        # The unit test of the package runs in make ci, not here.
        ("src/kn/supply/model.py", Scope((SUPPLY_TEST,), ())),
        # Through the conftest of the directory, which uses the database fixture.
        ("src/kn/books/load.py", Scope((FIXTURE_TEST,), ())),
        ("src/kn/quality/plan_diff.py", NOTHING),
        ("src/kn/quality/project_root.py", Scope((SUPPLY_TEST,), ())),
        ("tests/integration/support.py", Scope((STORAGE_TEST,), (STORAGE_TEST,))),
        ("tests/books/data/book.json", Scope((FIXTURE_TEST,), ())),
        (STORAGE_TEST, Scope((STORAGE_TEST,), (STORAGE_TEST,))),
        ("src/kn/db/rebuild.py", Scope((ALL,), (ALL,))),
        ("tests/integration/harness.py", Scope((ALL,), (ALL,))),
        ("uv.lock", Scope((ALL,), (ALL,))),
        # An unknown kind of file never hides a database failure.
        ("interchange/schema.json", Scope((ALL,), ())),
    ],
)
def test_a_change_selects_the_tests_that_use_it(project: Path, path: str, expected: Scope) -> None:
    assert scope(project, [path]) == expected


def test_no_change_selects_nothing(project: Path) -> None:
    assert scope(project, []) == NOTHING


def _git(root: Path, *args: str) -> None:
    env = {**os.environ, **GIT_IDENTITY, "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)


def test_changes_are_committed_edited_and_new_files_since_main(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(project, "init", "--quiet", "-b", "main")
    _git(project, "add", ".")
    _git(project, "commit", "--quiet", "-m", "base")
    _git(project, "checkout", "--quiet", "-b", "work")
    assert changed_paths(project) == []
    assert main(["database", "--root", str(project)]) == 0
    assert capsys.readouterr().out == ""
    (project / "docs").mkdir()
    (project / "docs/committed file.md").write_text("x\n", encoding="utf-8")
    _git(project, "add", ".")
    _git(project, "commit", "--quiet", "-m", "work")
    (project / SUPPLY_TEST).write_text("import kn.supply\n", encoding="utf-8")
    (project / "docs/new.md").write_text("x\n", encoding="utf-8")
    assert changed_paths(project) == [
        "docs/committed file.md",
        "docs/new.md",
        SUPPLY_TEST,
    ]
    assert changed_paths(project, "HEAD") == ["docs/new.md", SUPPLY_TEST]
    assert main(["database", "--root", str(project)]) == 0
    assert capsys.readouterr().out == f"{SUPPLY_TEST}\n"


def test_an_unknown_base_fails_instead_of_selecting_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(project, "init", "--quiet", "-b", "main")
    assert main(["heavy", "--root", str(project), "--base", "missing"]) == 1
    assert capsys.readouterr().out == ""


def test_this_repository_runs_the_identity_scale_tests_for_a_store_change() -> None:
    chosen = scope(discover_project_root(), ["src/kn/identity/store.py"])
    assert "tests/integration/test_identity_write_scale.py" in chosen.heavy
    assert "tests/integration/test_supply.py" not in chosen.heavy
