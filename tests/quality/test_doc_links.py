from pathlib import Path

import pytest

from kn.quality.doc_links import (
    anchors,
    broken_links,
    definitions,
    documentation_files,
    link_targets,
    main,
)
from kn.quality.markdown_sections import heading_anchor

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _write(root: Path, name: str, text: str) -> Path:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def test_repository_documentation_links_resolve() -> None:
    assert broken_links(PROJECT_ROOT) == []


def test_heading_slugs_drop_punctuation_and_number_duplicates(tmp_path: Path) -> None:
    document = _write(tmp_path, "docs/topic.md", "# API + CLI\n\n## Result\n\n## Result\n")

    assert heading_anchor("API + CLI") == "api--cli"
    assert anchors(document) == {"api--cli", "result", "result-1"}


def test_missing_file_and_anchor_are_both_reported(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "# Root\n\n[missing](docs/gone.md)\n[stale](docs/topic.md#old)\n",
    )
    _write(tmp_path, "docs/topic.md", "# Current heading\n")

    assert broken_links(tmp_path) == [
        "README.md:3: missing file -> docs/gone.md",
        "README.md:4: missing anchor -> docs/topic.md#old",
    ]


def test_external_and_fenced_links_are_ignored(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "# Root\n\n[web](https://example.com)\n\n```text\n[x](gone.md)\n```\n",
    )

    assert broken_links(tmp_path) == []


def test_wrapped_links_are_checked_and_reported_at_the_target_line(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "# Root\n\n- see [a long\n  title](docs/gone.md) and [another\n  one](docs/topic.md#old)\n"
        "- see [a split target](\n  gone.md\n  )\n",
    )
    _write(tmp_path, "docs/topic.md", "# Current heading\n")

    assert broken_links(tmp_path) == [
        "README.md:4: missing file -> docs/gone.md",
        "README.md:5: missing anchor -> docs/topic.md#old",
        "README.md:7: missing file -> gone.md",
    ]


def test_link_text_does_not_continue_past_a_blank_line_or_a_fence(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "# Root\n\nan open [bracket\n\ntext](gone.md)\n\n"
        "an open [bracket\n```text\ncode\n```\ntext](gone.md)\n",
    )

    assert broken_links(tmp_path) == []


def test_inline_code_and_titled_links_follow_the_rendered_document(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "# Root\n\n`[x](gone.md)` and `` [`x`](gone.md) ``\n\n    [x](gone.md)\n\n"
        '[titled](one.md "Title") and [see [b] here](two.md)\n\n![image](three.png)\n',
    )

    assert broken_links(tmp_path) == [
        "README.md:7: missing file -> one.md",
        "README.md:7: missing file -> two.md",
        "README.md:9: missing file -> three.png",
    ]


def test_a_broken_definition_is_reported_once_at_its_line(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "# Root\n\nSee [one][gone], [two][gone], [stale][], [good] and ![image][Good].\n\n"
        "[gone]: docs/gone.md\n[stale]: docs/topic.md#old\n[good]: docs/topic.md#current-heading\n"
        "[unused]: docs/unused.md\n",
    )
    _write(tmp_path, "docs/topic.md", "# Current heading\n")

    assert broken_links(tmp_path) == [
        "README.md:5: missing file -> docs/gone.md",
        "README.md:6: missing anchor -> docs/topic.md#old",
        "README.md:8: missing file -> docs/unused.md",
    ]


@pytest.mark.parametrize(
    ("text", "line"),
    [
        pytest.param("> [ref]: gone.md\n", 3, id="quotation"),
        pytest.param("- item\n\n  [ref]: gone.md\n", 5, id="list"),
        pytest.param("[ref]: gone.md 'Title'\n", 3, id="title"),
        pytest.param("[ref]: <gone.md>\n", 3, id="angle-brackets"),
        pytest.param("[ref]:\n  gone.md\n", 3, id="target-on-the-next-line"),
        pytest.param("[ref]: README.md\n[REF]: gone.md\n", 4, id="repeated-label"),
    ],
)
def test_every_form_of_definition_is_checked(tmp_path: Path, text: str, line: int) -> None:
    _write(tmp_path, "README.md", f"# Root\n\n{text}\n[x][ref]\n")

    assert broken_links(tmp_path) == [f"README.md:{line}: missing file -> gone.md"]


@pytest.mark.parametrize(
    ("text", "label"),
    [
        pytest.param("[x][nowhere]", "nowhere", id="full"),
        pytest.param("[nowhere][]", "nowhere", id="collapsed"),
        pytest.param("![x][nowhere]", "nowhere", id="image"),
        pytest.param("see _[x][nowhere]_", "nowhere", id="underscore-emphasis"),
        pytest.param("__[x][nowhere]__", "nowhere", id="underscore-strong"),
        pytest.param("[`x` and [y]][nowhere]", "nowhere", id="code-and-brackets-in-the-text"),
        pytest.param("[x][known][y][nowhere]", "nowhere", id="after-a-valid-reference"),
        pytest.param("| a |\n| --- |\n| [x][nowhere] |", "nowhere", id="table"),
        pytest.param("- item\n  [x][nowhere]", "nowhere", id="list"),
        pytest.param(
            "text\n[late]: README.md\n[x][late]", "late", id="no-definition-in-a-paragraph"
        ),
    ],
)
def test_a_reference_without_a_definition_is_reported(
    tmp_path: Path, text: str, label: str
) -> None:
    _write(tmp_path, "README.md", f"[known]: README.md\n\n{text}\n")

    line = 3 + text.count("\n")
    assert broken_links(tmp_path) == [f"README.md:{line}: missing definition -> {label}"]


def test_findings_follow_the_lines_and_name_readable_targets(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "README.md",
        "[ref]: a%20b.md\n\n[x][no\n  where]\n\n| a | b | c |\n| --- | --- | --- |\n"
        "| ` | [x](gone.md) | ` |\n\n[y][nowhere]\n",
    )

    assert broken_links(tmp_path) == [
        "README.md:1: missing file -> a b.md",
        "README.md:3: missing definition -> no where",
        "README.md:8: missing file -> gone.md",
        "README.md:10: missing definition -> nowhere",
    ]


def test_a_wrapped_reference_is_reported_at_the_line_of_its_label(tmp_path: Path) -> None:
    _write(tmp_path, "README.md", "# Root\n\nsee [a long\ntitle][nowhere] here\n")

    assert broken_links(tmp_path) == ["README.md:4: missing definition -> nowhere"]


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("- [ ] open\n- [x] done [note]", id="task-box-and-word"),
        pytest.param("matrix[0][1], cube[i][j][k] and name_[0][1]", id="index-expression"),
        pytest.param("A claim.[^1][^2]\n\n[^1]: Source\n[^2]: Another source.", id="footnotes"),
        pytest.param("\\[x][nowhere] and [x]\\[nowhere]", id="escaped"),
        pytest.param("[x] [nowhere], [x][ ] and [][]", id="separate-or-empty-brackets"),
        pytest.param("`[x][nowhere]` and ``[x][`nowhere`]``", id="code-span"),
        pytest.param("```text\n[x][nowhere]\n[ref]: gone.md\n```", id="fence"),
        pytest.param("~~~text\n[x][nowhere]\n[ref]: gone.md\n~~~", id="tilde-fence"),
        pytest.param("````text\n```\n[x][nowhere]\n```\n[ref]: gone.md\n````", id="nested-fence"),
        pytest.param("    [x][nowhere]\n    [ref]: gone.md", id="indented-code"),
        pytest.param("<!--\n[x][nowhere]\n[ref]: gone.md\n-->", id="comment"),
        pytest.param("[a][b][known] and [a][b](README.md)", id="text-before-a-link"),
        pytest.param("[web][site]\n\n[site]: https://example.com/gone.md", id="external"),
    ],
)
def test_text_that_is_not_a_project_link_is_ignored(tmp_path: Path, text: str) -> None:
    _write(tmp_path, "README.md", f"[known]: README.md\n\n{text}\n")

    assert broken_links(tmp_path) == []


def test_a_link_in_a_footnote_is_checked(tmp_path: Path) -> None:
    _write(tmp_path, "README.md", "A claim.[^1]\n\n[^1]: [Source](gone.md)\n")

    assert broken_links(tmp_path) == ["README.md:3: missing file -> gone.md"]


def test_link_targets_resolve_references_with_the_definitions_of_the_document() -> None:
    document = "[a b]: first.md\n[A  B]: second.md\n[web]: https://example.com\n"
    text = "[x][A b], [y](inline.md), [z][web] and [u][nowhere]"

    assert link_targets(text, definitions(document)) == ["first.md", "inline.md"]
    assert link_targets(text) == ["inline.md"]


def test_cursor_rule_is_part_of_documentation_sources(tmp_path: Path) -> None:
    cursor_rule = _write(tmp_path, ".cursor/rules/project.mdc", "# Rule\n")

    assert documentation_files(tmp_path) == [cursor_rule]


def test_main_returns_failure_for_a_broken_link(tmp_path: Path) -> None:
    _write(tmp_path, "README.md", "# Root\n\n[x](missing.md)\n")

    assert main(["--root", str(tmp_path)]) == 1


@pytest.mark.parametrize(
    "fence",
    [
        pytest.param("```text\n# Example\n```", id="backticks"),
        pytest.param("~~~text\n# Example\n~~~", id="tildes"),
        pytest.param("````text\n```\ncode\n```\n# Example\n````", id="nested"),
        pytest.param("````text\n```\n# Example\n```\n````", id="inner-of-nested"),
        pytest.param("<!--\n```\n# Example\n```\n-->", id="comment"),
    ],
)
def test_a_link_to_a_heading_in_code_is_a_missing_anchor(tmp_path: Path, fence: str) -> None:
    _write(tmp_path, "README.md", "[x](docs/topic.md#example)\n[y](docs/topic.md#shown)\n")
    _write(tmp_path, "docs/topic.md", f"# Topic\n\n{fence}\n\n# Shown\n")

    assert broken_links(tmp_path) == ["README.md:1: missing anchor -> docs/topic.md#example"]


@pytest.mark.parametrize("mark", ["```", "~~~", "````"])
def test_an_unclosed_fence_is_reported_where_it_opens(tmp_path: Path, mark: str) -> None:
    closing = "```\n" if mark == "````" else ""
    _write(tmp_path, "README.md", "# Root\n\n[x](docs/topic.md#hidden)\n[y](gone.md)\n")
    _write(tmp_path, "docs/topic.md", f"# Topic\n\n{mark}text\ncode\n{closing}\n# Hidden\n")

    assert broken_links(tmp_path) == [
        "README.md:3: missing anchor -> docs/topic.md#hidden",
        "README.md:4: missing file -> gone.md",
        "docs/topic.md:3: unclosed code fence",
    ]
