from pathlib import Path

import pytest

from kn.quality.known_limits import CURRENT_DIR, limit_findings, main
from tests.quality._plan_fixture import write_project

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _project(root: Path, page: str) -> Path:
    write_project(root)
    path = root / CURRENT_DIR / "area" / "topic.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return root


def test_every_limitation_of_the_repository_has_an_open_task() -> None:
    assert limit_findings(PROJECT_ROOT) == []


@pytest.mark.parametrize(
    "heading", ["Known limitations", "Known limits", "Package and limitations"]
)
def test_a_limitation_without_an_open_task_is_refused(tmp_path: Path, heading: str) -> None:
    page = f"# Topic\n\n## {heading}\n\n- Slow.\n  `no-such-task` owns it.\n- `build-feature` owns it.\n"
    root = _project(tmp_path, page)

    (finding,) = limit_findings(root)

    assert "topic.md: Slow. `no-such-task` owns it.: name the open task" in finding
    assert main(["--root", str(root)]) == 1


@pytest.mark.parametrize(
    "page",
    [
        "# Topic\n\n## Known limitations\n\n- Slow. The [task](../../plan.md#build-feature).\n",
        "# Topic\n\n## Known limitations\n\n- `build-feature`.\n\n## Boundaries\n\n- No sync.\n",
        "# Topic\n\n## Usage\n\n```text\n## Known limitations\n- Slow.\n```\n",
        "# Topic\n\n## Rate limit\n\n- One request each second.\n",
    ],
)
def test_an_owned_limitation_and_a_boundary_pass(tmp_path: Path, page: str) -> None:
    assert limit_findings(_project(tmp_path, page)) == []


def test_prose_and_subsections_of_the_section_count(tmp_path: Path) -> None:
    page = "# Topic\n\n## Known limitations\n\nIt can lose a row.\n\n### Speed\n\nIt is slow.\n"

    assert len(limit_findings(_project(tmp_path, page))) == 1
