"""Task gates follow the changed behavior and widen on unknown impact."""

import subprocess
from pathlib import Path

import pytest

from kn.quality.task_policy import BOUNDARIES
from kn.quality.task_tests import ChangeError, changed_paths, task_tests

ROOT = Path(__file__).resolve().parents[2]


def test_prose_needs_no_test_but_executable_inputs_do() -> None:
    assert task_tests(ROOT, ["docs/guide/development.md"]).mode == "docs"
    for path in (
        "docs/guide/templates/input.yaml",
        "tests/conftest.py",
        "src/kn/new.py",
        "tests/test_deleted.py",
        "pyproject.toml",
    ):
        choice = task_tests(ROOT, [path, "tests/test_cli.py"])
        assert (choice.mode, choice.units) == ("broad", ("tests",))
        assert choice.files == ("tests/test_cli.py",)
        assert set(choice.boundaries) == {case for cases in BOUNDARIES.values() for case in cases}
    assert task_tests(ROOT, []).mode == "broad"


def test_unit_edit_and_changed_regression_need_no_unrelated_service() -> None:
    choice = task_tests(ROOT, ["src/kn/quality/host.py", "tests/test_cli.py"])
    assert choice.units == ("tests/quality",)
    assert choice.files == ("tests/test_cli.py",)
    assert not choice.boundaries


def test_the_command_reads_edited_and_new_files_from_git(tmp_path: Path) -> None:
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
    assert changed_paths(tmp_path) == ["tests/test_edited.py", "tests/test_new.py"]
    with pytest.raises(ChangeError):
        changed_paths(tmp_path, "missing")


def test_production_writes_select_unchanged_transaction_checks() -> None:
    result = task_tests(ROOT, ["src/kn/identity/store.py"])
    assert result.units == ("tests/identity",)
    assert any("rollback_and_retry" in case for case in result.boundaries)
    assert any("concurrent_sql" in case for case in result.boundaries)
    assert not any("inventree" in case for case in result.boundaries)
    assert task_tests(ROOT, ["src/kn/db/migrations/upgrade.py"]).mode == "broad"
    assert task_tests(ROOT, ["src/kn/identity/journal.py"]).mode == "broad"
    assert task_tests(ROOT, ["locales/uk/messages.po"]).units == ("tests/i18n",)


def test_a_missing_or_wrongly_marked_boundary_is_not_a_pass() -> None:
    from kn.quality.task_tests import Selection
    from tests.task_gate import Probe

    case = "tests/service/test_transfer.py::test_rollback"
    probe = Probe(Selection("focused", boundaries=(case,)))
    probe.units.add(case)
    with pytest.raises(ChangeError, match="test_rollback"):
        probe.selected()
    probe.units.clear()
    probe.services.add(case + "[commit]")
    assert case + "[commit]" in probe.selected()


def test_required_cases_cannot_skip_or_disappear(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from tests.gate_evidence import Evidence

    selected = tmp_path / "cases"
    selected.write_text("one\ntwo\n", encoding="ascii")
    monkeypatch.setenv("TASK_LIST", str(selected))
    gate = Evidence("task")
    gate.pytest_runtest_logreport(
        SimpleNamespace(nodeid="one", when="call", skipped=False, passed=True)
    )
    gate.pytest_runtest_logreport(SimpleNamespace(nodeid="two", when="setup", skipped=True))
    assert gate.missing == gate.skipped == {"two"}
    manager = SimpleNamespace(get_plugin=lambda name: None)
    session = SimpleNamespace(config=SimpleNamespace(pluginmanager=manager), exitstatus=0)
    gate.pytest_sessionfinish(session, 0)
    assert session.exitstatus == pytest.ExitCode.TESTS_FAILED


def test_only_adapter_boundaries_need_a_live_service() -> None:
    from kn.quality.task_tests import adapters

    root = "src/kn/interchange/inventree/"
    assert not adapters(["src/kn/identity/store.py", root + "mapping.py"])
    assert adapters([root + "access.py", root + "export/write.py"]) == ("test-inventree",)
    assert adapters(["interchange/inventree/profiles/api-570.yaml"]) == ("test-inventree",)
