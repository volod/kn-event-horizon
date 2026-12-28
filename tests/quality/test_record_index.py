import logging
from pathlib import Path

import pytest

from kn.quality.plan_brief import task_brief
from kn.quality.record_index import RECORDS_DIR, RECORDS_INDEX, index_findings, main
from tests.quality._plan_fixture import SPEC, write_project

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIRST = "0001-feature-first.md"
SECOND = "0002-adhoc-second.md"
THIRD = "0003-feature-third.md"
RECORDS = (FIRST, SECOND, THIRD)
HEADER = "| Sequence | Task | Record |\n| --- | --- | --- |\n"


def _row(record: str, sequence: str | None = None) -> str:
    return f"| {sequence or record[:4]} | `task` | [Record]({record}) |\n"


ROWS = "".join(_row(record) for record in RECORDS)


def _index(rows: str = ROWS, following: str = "0004", header: str = HEADER) -> str:
    return f"# Task Records\n\n{header}{rows}\nNext unused sequence is `{following}`.\n"


def _write(root: Path, index: str | None, records: tuple[str, ...] = RECORDS) -> Path:
    directory = root / RECORDS_DIR
    directory.mkdir(parents=True)
    for name in (*records, "template.md"):
        (directory / name).write_text("# Record\n", encoding="utf-8")
    if index is not None:
        (root / RECORDS_INDEX).write_text(index, encoding="utf-8")
    return root


def test_the_repository_index_is_complete_and_names_the_next_sequence() -> None:
    assert index_findings(PROJECT_ROOT) == []


def test_a_complete_index_passes(tmp_path: Path) -> None:
    assert index_findings(_write(tmp_path, _index())) == []


def test_a_row_can_link_its_record_by_reference(tmp_path: Path) -> None:
    rows = _row(FIRST) + "| 0002 | `task` | [Second \\| one][The-record] |\n" + _row(THIRD)
    index = _index(rows) + f"\n[the-Record]: {SECOND}\n"

    assert index_findings(_write(tmp_path, index)) == []


def test_a_repeated_definition_does_not_change_the_record_of_a_row(tmp_path: Path) -> None:
    rows = _row(FIRST) + "| 0002 | `task` | [Second][record] |\n" + _row(THIRD)
    index = _index(rows) + f"\n[record]: {SECOND}\n[record]: {THIRD}\n"

    assert index_findings(_write(tmp_path, index)) == []


def test_an_unused_number_between_records_is_not_a_finding(tmp_path: Path) -> None:
    index = _index(_row(FIRST) + _row(THIRD))

    assert index_findings(_write(tmp_path, index, (FIRST, THIRD))) == []


def test_an_index_without_records_starts_at_the_first_sequence(tmp_path: Path) -> None:
    assert index_findings(_write(tmp_path / "first", _index("", "0001"), ())) == []

    findings = index_findings(_write(tmp_path / "later", _index("", "0002"), ()))
    assert findings == [f"{RECORDS_INDEX}: next unused sequence is `0002`, expected `0001`"]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param(
            _row(FIRST) + _row(THIRD),
            [f"{RECORDS_DIR / SECOND}: no row in {RECORDS_INDEX}"],
            id="missing-row",
        ),
        pytest.param(
            ROWS + _row("0004-feature-gone.md"),
            [f"{RECORDS_INDEX}:8: `0004-feature-gone.md` is not a record in {RECORDS_DIR}"],
            id="row-without-file",
        ),
        pytest.param(
            _row(FIRST) + _row(THIRD) + _row(SECOND),
            [f"{RECORDS_INDEX}:7: `{SECOND}` is out of order: 0002 follows 0003"],
            id="misordered-row",
        ),
        pytest.param(
            _row(THIRD) + _row(FIRST) + _row(SECOND),
            [f"{RECORDS_INDEX}:6: `{FIRST}` is out of order: 0001 follows 0003"],
            id="one-misplaced-row-is-one-finding",
        ),
        pytest.param(
            ROWS + _row(THIRD),
            [f"{RECORDS_INDEX}:8: `{THIRD}` repeats sequence 0003"],
            id="repeated-row",
        ),
        pytest.param(
            _row(FIRST) + _row(SECOND) + _row(THIRD, "0004"),
            [f"{RECORDS_INDEX}:7: `{THIRD}` is listed as 0004"],
            id="wrong-row-sequence",
        ),
        pytest.param(
            ROWS.replace("| 0002 |", "| 2 |"),
            [f"{RECORDS_INDEX}:6: `{SECOND}` has no four-digit sequence: '2'"],
            id="malformed-sequence",
        ),
        pytest.param(
            ROWS + "| 0004 | `task` | no link |\n",
            [f"{RECORDS_INDEX}:8: row 0004 must link one record"],
            id="row-without-link",
        ),
        pytest.param(
            ROWS + f"| 0004 | `task` | [One]({FIRST}) [Two]({SECOND}) |\n",
            [f"{RECORDS_INDEX}:8: row 0004 must link one record"],
            id="row-with-two-links",
        ),
        pytest.param(
            ROWS + f"| 0004 | `task` | [Record]({THIRD}) | more |\n",
            [f"{RECORDS_INDEX}:8: row 0004 must link one record"],
            id="row-with-an-extra-cell",
        ),
        pytest.param(
            ROWS + "\n" + _row("0004-feature-gone.md"),
            [f"{RECORDS_INDEX}:9: `0004-feature-gone.md` is outside the table"],
            id="row-below-the-table",
        ),
        pytest.param(
            ROWS + "| new | `task` | no link |\n",
            [
                f"{RECORDS_INDEX}:8: row new must link one record",
                f"{RECORDS_INDEX}:8: row has no four-digit sequence: 'new'",
            ],
            id="row-without-sequence-or-link",
        ),
        pytest.param(
            _row(FIRST) + "| 0002 | `task` | [Second][nowhere] |\n" + _row(THIRD),
            [
                f"{RECORDS_INDEX}:6: row 0002 must link one record",
                f"{RECORDS_DIR / SECOND}: no row in {RECORDS_INDEX}",
            ],
            id="undefined-reference",
        ),
    ],
)
def test_a_wrong_row_is_reported(tmp_path: Path, rows: str, expected: list[str]) -> None:
    assert index_findings(_write(tmp_path, _index(rows))) == expected


def test_two_records_with_one_sequence_are_reported(tmp_path: Path) -> None:
    other = "0003-feature-other-branch.md"
    records = (FIRST, SECOND, other, THIRD)
    duplicate = f"{RECORDS_DIR / THIRD}: sequence 0003 is already used by {other}"

    unlisted = index_findings(_write(tmp_path / "unlisted", _index(), records))
    assert unlisted == [duplicate, f"{RECORDS_DIR / other}: no row in {RECORDS_INDEX}"]

    rows = _row(FIRST) + _row(SECOND) + _row(other) + _row(THIRD)
    listed = index_findings(_write(tmp_path / "listed", _index(rows), records))
    assert listed == [duplicate, f"{RECORDS_INDEX}:8: `{THIRD}` repeats sequence 0003"]


@pytest.mark.parametrize("name", ["feature-task.md", "004-feature-task.md", "00004-feature.md"])
def test_a_record_without_a_four_digit_sequence_is_reported(tmp_path: Path, name: str) -> None:
    findings = index_findings(_write(tmp_path, _index(), (*RECORDS, name)))

    assert findings == [f"{RECORDS_DIR / name}: name must be NNNN-<group>-<task-id>.md"]


@pytest.mark.parametrize("stated", ["0001", "0003", "0005", "4", ""])
def test_a_wrong_next_sequence_names_the_last_record(tmp_path: Path, stated: str) -> None:
    findings = index_findings(_write(tmp_path, _index(following=stated)))

    assert findings == [
        f"{RECORDS_INDEX}: next unused sequence is `{stated}`, expected `0004` after `{THIRD}`"
    ]


@pytest.mark.parametrize("copies", [0, 2])
def test_the_next_sequence_is_stated_once(tmp_path: Path, copies: int) -> None:
    text, _, sentence = _index().rpartition("Next")
    index = text + f"Next{sentence}\n" * copies

    assert index_findings(_write(tmp_path, index)) == [
        f"{RECORDS_INDEX}: must state 'Next unused sequence is `0004`' once"
    ]


@pytest.mark.parametrize(
    "index",
    [
        pytest.param("", id="empty"),
        pytest.param(_index(header=HEADER.replace("Sequence", "Number")), id="other-columns"),
        pytest.param(_index(header=HEADER.splitlines(keepends=True)[0]), id="no-delimiter-row"),
        pytest.param(f"```markdown\n{_index()}```\n", id="fenced"),
        pytest.param(f"<!--\n{_index()}-->\n", id="comment"),
        pytest.param(f"<!--\n{_index()}", id="open-comment"),
        pytest.param(_index(header=HEADER.replace("| --- |\n", "|\n")), id="short-delimiter-row"),
    ],
)
def test_an_index_without_its_table_is_one_finding(tmp_path: Path, index: str) -> None:
    assert index_findings(_write(tmp_path, index)) == [
        f"{RECORDS_INDEX}: no table with the columns Sequence, Task, Record"
    ]


def test_a_numbered_row_above_the_table_is_reported(tmp_path: Path) -> None:
    index = _row("0004-feature-gone.md") + "\n" + _index()

    assert index_findings(_write(tmp_path, index)) == [
        f"{RECORDS_INDEX}:1: `0004-feature-gone.md` is outside the table"
    ]


def test_a_comment_or_another_table_does_not_shift_or_add_rows(tmp_path: Path) -> None:
    rows = ROWS + _row("0004-feature-gone.md")
    other = "\n| Status | Meaning |\n| --- | --- |\n| open | Work remains |\n"
    index = "<!--\nHidden\n-->\n" + _index(rows) + other

    assert index_findings(_write(tmp_path, index)) == [
        f"{RECORDS_INDEX}:11: `0004-feature-gone.md` is not a record in {RECORDS_DIR}"
    ]


def test_a_missing_index_is_reported(tmp_path: Path) -> None:
    expected = [f"missing required document: {RECORDS_INDEX}"]

    assert index_findings(tmp_path) == expected
    assert index_findings(_write(tmp_path, None)) == expected


def test_the_task_brief_and_the_index_name_the_same_sequence(tmp_path: Path) -> None:
    spec = SPEC + "\n## Feature\n\nThe feature promise.\n"
    root = _write(write_project(tmp_path, spec=spec), _index())
    assert index_findings(root) == []
    assert "records/0004-feature-build-feature.md" in task_brief(root, "build-feature")


def test_main_reports_findings_and_sets_the_exit_status(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    valid = _write(tmp_path / "valid", _index())
    stale = _write(tmp_path / "stale", _index(following="0003"))

    assert main(["--root", str(valid)]) == 0
    assert main(["--root", str(stale)]) == 1
    assert THIRD in caplog.text
    assert "[record-index] 1 finding(s)" in caplog.text


def test_an_unclosed_fence_in_a_comment_does_not_hide_the_index(tmp_path: Path) -> None:
    index = f"<!--\n```text\nHidden\n-->\n{_index()}"

    assert index_findings(_write(tmp_path, index)) == []


@pytest.mark.parametrize(
    "fence",
    [
        pytest.param("~~~text\n{}~~~\n", id="tildes"),
        pytest.param("````text\n```\n{}```\n````\n", id="nested"),
        pytest.param("```html\n<!--\n{}```\n", id="comment-mark"),
    ],
)
def test_every_kind_of_fence_hides_its_rows_and_sequence(tmp_path: Path, fence: str) -> None:
    example = _row("0009-feature-example.md") + "Next unused sequence is `0010`.\n"
    index = fence.format(example) + "\n" + _index()

    assert index_findings(_write(tmp_path, index)) == []
