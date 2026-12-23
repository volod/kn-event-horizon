import subprocess
from pathlib import Path

import pytest

from kn.quality import markdown_format
from kn.quality.markdown_format import changed_documents, format_markdown, main

LONG = "A paragraph that is much longer than the limit of forty characters.\n"
WRAPPED = "A paragraph that is much longer than the\nlimit of forty characters.\n"


def _git(root: Path, *arguments: str) -> None:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    subprocess.run(["git", "-C", str(root), *identity, *arguments], check=True, capture_output=True)


def _repository(root: Path, **files: str) -> None:
    for name, text in files.items():
        (root / f"{name}.md").write_text(text, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "docs")


def test_long_paragraph_breaks_between_words() -> None:
    assert format_markdown(LONG, 40) == WRAPPED


def test_long_line_rewraps_its_whole_paragraph_and_no_other() -> None:
    before = "First short line.\nSecond short line.\n\n"
    long = "This opening line is longer than forty characters are.\nA short line.\nThe end.\n"

    assert format_markdown(before + long, 40) == before + (
        "This opening line is longer than forty\ncharacters are. A short line. The end.\n"
    )


def test_paragraph_that_fits_keeps_its_own_line_breaks() -> None:
    text = "One sentence.\nAnother sentence.\n"

    assert format_markdown(text, 40) == text


def test_last_word_may_cross_the_limit_as_in_the_lint_rule() -> None:
    text = "[a guide](https://example.com/a/long/address/of/a/page)\n"

    assert format_markdown(text, 40) == text


def test_list_and_quote_prefixes_continue_on_wrapped_lines() -> None:
    text = (
        "- an item that is longer than forty characters are\n"
        "  1. a nested item that is also longer than that is\n\n"
        "> a quotation that is longer than forty characters are\n"
    )

    assert format_markdown(text, 40) == (
        "- an item that is longer than forty\n"
        "  characters are\n"
        "  1. a nested item that is also longer\n"
        "     than that is\n\n"
        "> a quotation that is longer than forty\n"
        "> characters are\n"
    )


def test_code_spans_and_links_stay_on_one_line() -> None:
    text = "Run this command: `make plan-task TASK=x` or read [the whole guide](guide.md).\n"

    assert format_markdown(text, 40) == (
        "Run this command:\n`make plan-task TASK=x` or read\n[the whole guide](guide.md).\n"
    )


def test_link_text_wraps_when_the_link_does_not_fit_a_line() -> None:
    text = "[a link with a text that is longer than one line](guide.md)\n"

    assert format_markdown(text, 40) == (
        "[a link with a text that is longer than\none line](guide.md)\n"
    )


@pytest.mark.parametrize("marker", ["-", "+", "1.", "2)", "#", ">", "---", "<div>"])
def test_wrapped_line_never_starts_another_block(marker: str) -> None:
    text = f"These words fill nearly one entire line {marker} and the rest follows here.\n"

    lines = format_markdown(text, 40).splitlines()

    assert len(lines) > 1
    assert not any(line.startswith(marker) for line in lines)


@pytest.mark.parametrize("mark", ["  ", "\\"])
def test_hard_line_break_is_kept(mark: str) -> None:
    text = f"A first part that is longer than forty characters is{mark}\nand a second part.\n"

    assert format_markdown(text, 40) == (
        f"A first part that is longer than forty\ncharacters is{mark}\nand a second part.\n"
    )


def test_spacing_between_blocks_is_not_touched() -> None:
    text = f"# Title\n{LONG}- one\n- two\n\n\n\n## Next\n```text\na\n\n\nb\n```\nEnd.\n\n"

    assert format_markdown(text, 40) == text.replace(LONG, WRAPPED)


def test_headings_tables_and_code_are_not_wrapped() -> None:
    words = "word " * 12
    text = f"# {words}end\n\n| a |\n| --- |\n| {words}|\n\n```text\n{words}end\n```\n"

    assert format_markdown(text, 40) == text


def test_change_of_the_rendered_document_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _repository(tmp_path, README="# Title\n")
    document = tmp_path / "README.md"
    document.write_text(LONG, encoding="utf-8")
    monkeypatch.setattr(markdown_format, "_reformatted", lambda *_: "Other text.\n")

    assert main(["--root", str(tmp_path)]) == 0
    assert document.read_text(encoding="utf-8") == LONG
    assert "README.md: not formatted" in caplog.text


def test_only_changed_documents_are_formatted(tmp_path: Path) -> None:
    long = LONG.strip() * 3 + "\n"
    _repository(tmp_path, README=long, AGENTS="# Rules\n", CLAUDE="# Claude\n")
    (tmp_path / "AGENTS.md").write_text(f"# Rules\n{long}", encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text(f"# Claude\n{long}", encoding="utf-8")
    _git(tmp_path, "add", "CLAUDE.md")
    created = tmp_path / "docs" / "new page.md"
    created.parent.mkdir()
    created.write_text(long, encoding="utf-8")

    assert main(["--root", str(tmp_path)]) == 0

    assert (tmp_path / "README.md").read_text(encoding="utf-8") == long
    for changed in (tmp_path / "AGENTS.md", tmp_path / "CLAUDE.md", created):
        lines = changed.read_text(encoding="utf-8").splitlines()
        assert max(len(line) for line in lines) <= markdown_format.LINE_LENGTH
    assert not list(tmp_path.rglob("*.tmp"))


def test_no_document_is_formatted_outside_a_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    (tmp_path / "README.md").write_text("# Title\n", encoding="utf-8")

    assert changed_documents(tmp_path) == []
