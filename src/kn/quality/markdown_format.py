"""Rewrap Markdown paragraphs that have a long line, without changing the rendered document."""

import argparse
import logging
import re
import subprocess
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.token import Token

from kn.quality.doc_links import documentation_files
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

LINE_LENGTH = 100
"""The line length that the MD013 rule of `make lint-md` allows."""

_HARD_BREAK = re.compile(r"(?: {2,}|\\)$")
_CODE_SPAN = r"(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"
_LINK = r"!?\[(?:`[^`]*`|\\.|[^\[\]`\\])*\](?:\([^()]*\)|\[[^\[\]]*\])"
_UNIT = re.compile(rf"(?:\\\S|{_CODE_SPAN}|{_LINK}|\S)+")
"""A word, or a code span or link with the characters attached to it."""
_BLOCK_START = re.compile(r"[-+*]$|\d{1,9}[.)]$|#{1,6}$|=+$|-{2,}$|[-*_]{3,}$|>|```|~~~|<|\|")
"""A unit that could start another block at the beginning of a line."""


def _render_soft_break(*_: Any) -> str:
    return " "


def _render_text(_: Any, tokens: Sequence[Token], index: int, *__: Any) -> str:
    return re.sub(r"\s+", " ", tokens[index].content)


def _parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark").enable("table")
    parser.add_render_rule("softbreak", _render_soft_break)
    parser.add_render_rule("text", _render_text)
    return parser


def _too_long(line: str, width: int) -> bool:
    """Apply the MD013 rule: the last word of a line may cross the limit."""
    return any(character.isspace() for character in line[width:])


def _units(text: str, width: int) -> list[str]:
    """Split text where a line may end, keeping code spans and links whole when they fit."""
    units: list[str] = []
    for match in _UNIT.finditer(text):
        for unit in match[0].split() if _too_long(match[0], width) else [match[0]]:
            if units and _BLOCK_START.match(unit):
                units[-1] += f" {unit}"
            else:
                units.append(unit)
    return units


def _fill(text: str, width: int) -> list[str]:
    """Return the text as lines of at most `width` characters where its units allow it."""
    lines: list[str] = []
    for unit in _units(text, width):
        if lines and len(lines[-1]) + 1 + len(unit) <= width:
            lines[-1] += f" {unit}"
        else:
            lines.append(unit)
    return lines


def _wrapped(source: list[str], content: str, width: int) -> list[str]:
    """Wrap one paragraph, keeping its list or quote prefix and its hard line breaks."""
    first = content.split("\n", 1)[0].strip()
    prefix = source[0][: source[0].index(first)]
    continuation = re.sub(r"[^>]", " ", prefix)
    room = width - len(prefix)
    lines: list[str] = []
    pending: list[str] = []
    rows = content.split("\n")
    for number, row in enumerate(rows, 1):
        broken = _HARD_BREAK.search(row) if number < len(rows) else None
        mark = broken[0][:2] if broken else ""
        pending.append(row.removesuffix(broken[0]) if broken else row)
        if broken or number == len(rows):
            filled = _fill(" ".join(pending), room - len(mark))
            lines += [*filled[:-1], filled[-1] + mark]
            pending = []
    return [prefix + lines[0], *(continuation + line for line in lines[1:])]


def _reformatted(text: str, tokens: list[Token], width: int) -> str:
    lines = text.split("\n")
    result: list[str] = []
    done = 0
    for token, inline in pairwise(tokens):
        if token.type != "paragraph_open" or token.map is None:
            continue
        start, stop = token.map
        if any(_too_long(line, width) for line in lines[start:stop]):
            result += lines[done:start] + _wrapped(lines[start:stop], inline.content, width)
            done = stop
    return "\n".join(result + lines[done:])


def format_markdown(text: str, width: int = LINE_LENGTH) -> str:
    """Rewrap each whole paragraph that has a line over the limit and keep every other line.

    Raises:
        ValueError: The result would render differently.
    """
    parser = _parser()
    formatted = _reformatted(text, parser.parse(text), width)
    if parser.render(formatted) != parser.render(text):
        raise ValueError("formatting would change the rendered document")
    return formatted


def _git(root: Path, *arguments: str) -> str | None:
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments], capture_output=True, text=True, check=False
    )
    return completed.stdout if completed.returncode == 0 else None


def changed_documents(root: Path) -> list[Path]:
    """Return the Markdown documentation that differs from the last commit, or is new.

    Outside a Git repository no document counts as changed.
    """
    top = _git(root, "rev-parse", "--show-toplevel")
    status = _git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
    if top is None or status is None:
        return []
    changed = {Path(top.rstrip("\n")) / entry[3:] for entry in status.split("\0") if entry}
    return [path for path in documentation_files(root) if path.suffix == ".md" and path in changed]


def format_files(root: Path, paths: Sequence[Path]) -> list[Path]:
    """Format the files in place and return those that changed."""
    formatted: list[Path] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        try:
            result = format_markdown(text)
        except ValueError as error:
            _LOG.warning("WARNING: %s: not formatted: %s", path.relative_to(root), error)
            continue
        if result != text:
            temporary = path.with_name(f".{path.name}.tmp")
            temporary.write_text(result, encoding="utf-8")
            temporary.chmod(path.stat().st_mode)
            temporary.replace(path)
            formatted.append(path)
    return formatted


def main(argv: Sequence[str] | None = None) -> int:
    """Format the changed Markdown documentation."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="format changed Markdown documentation")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    paths = changed_documents(root)
    formatted = format_files(root, paths)
    for path in formatted:
        _LOG.info("formatted %s", path.relative_to(root))
    _LOG.info("[format-md] %d of %d file(s) formatted", len(formatted), len(paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
