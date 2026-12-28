from pathlib import Path

import pytest

from kn.quality.record_index import RECORDS_DIR, RECORDS_INDEX
from kn.quality.record_outcomes import FIRST_RECORD, main, outcome_findings
from tests.quality._plan_fixture import write_project

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TABLE = "| ID | Trigger | Outcome |\n| --- | --- | --- |\n| D-1 | A crash | {} |\n"


def _project(root: Path, found: str, status: str = "accepted") -> Path:
    write_project(root)
    directory = root / RECORDS_DIR
    directory.mkdir(parents=True)
    (root / RECORDS_INDEX).write_text("| 0001 | `earlier-task` | x |\n", encoding="utf-8")
    text = (
        f"# Record\n\n## Discovered work\n\n{found}\n## Acceptance evidence\n\nStatus: {status}.\n"
    )
    (directory / f"{FIRST_RECORD}-feature-first.md").write_text(text, encoding="utf-8")
    return root


def test_every_accepted_record_of_the_repository_resolves_its_findings() -> None:
    assert outcome_findings(PROJECT_ROOT) == []


@pytest.mark.parametrize(
    "outcome",
    [
        "Fixed. `test_a` passes",
        "**Fixed**",
        "False alarm: the input is refused",
        "New task `build-feature`",
        "`earlier-task`",
    ],
)
def test_a_fix_or_a_known_task_resolves_a_finding(tmp_path: Path, outcome: str) -> None:
    assert outcome_findings(_project(tmp_path, TABLE.format(outcome))) == []


@pytest.mark.parametrize(
    "outcome",
    ["", "Documented as a known limitation", "Reported to the owner", "New task `no-such-task`"],
)
def test_a_finding_that_is_only_documented_is_refused(tmp_path: Path, outcome: str) -> None:
    root = _project(tmp_path, TABLE.format(outcome))

    (finding,) = outcome_findings(root)

    assert "D-1: end with Fixed, False alarm or the ID of a known task" in finding
    assert main(["--root", str(root)]) == 1


def test_a_finding_outside_the_table_is_refused(tmp_path: Path) -> None:
    (finding,) = outcome_findings(_project(tmp_path, "The load can crash on an empty file.\n"))

    assert "list each finding in the table" in finding


def test_nothing_found_and_an_open_record_pass(tmp_path: Path) -> None:
    assert outcome_findings(_project(tmp_path / "none", "None.\n")) == []
    assert outcome_findings(_project(tmp_path / "open", TABLE.format(""), "open")) == []
