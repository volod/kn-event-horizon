"""The database tests of a task: the end-to-end tests and the changed test files."""

import ast
import subprocess
from pathlib import Path

import pytest

from kn.quality.task_tests import END_TO_END, main, task_tests
from tests.deploy.make_dry_run import ROOT


@pytest.mark.parametrize("test", END_TO_END)
def test_each_end_to_end_test_exists_and_is_not_heavy(test: str) -> None:
    path, _, name = test.partition("::")
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    (function,) = (
        item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == name
    )
    assert not any("heavy" in ast.unparse(item) for item in function.decorator_list)


def test_changed_test_files_join_and_are_not_named_twice(tmp_path: Path) -> None:
    file = END_TO_END[0].partition("::")[0]
    for path in (file, "tests/a/test_new.py", "tests/a/support.py", "src/kn/test_x.py"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).touch()
    changed = [file, "tests/a/test_new.py", "tests/a/support.py", "src/kn/test_x.py"]
    # A deleted test file cannot run.
    chosen = task_tests(tmp_path, [*changed, "tests/a/test_gone.py"])
    assert chosen == sorted([file, "tests/a/test_new.py", *END_TO_END[1:]])


def test_the_command_reads_edited_and_new_files_from_git(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def git(*args: str) -> None:
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.org")
        subprocess.run(["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True)

    (tmp_path / "tests").mkdir()
    for name in ("test_edited.py", "test_same.py"):
        (tmp_path / "tests" / name).write_text("", encoding="ascii")
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "start")
    (tmp_path / "tests/test_edited.py").write_text("x = 1\n", encoding="ascii")
    (tmp_path / "tests/test_new.py").touch()
    assert main(["--root", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == sorted(["tests/test_edited.py", "tests/test_new.py", *END_TO_END])
    assert main(["--root", str(tmp_path), "--base", "missing"]) == 1
