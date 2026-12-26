"""Find the fenced code of a Markdown document as readers see it. Every check uses this rule."""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from markdown_it import MarkdownIt
from markdown_it.token import Token

_FENCE = "fence"
_RAW_HTML = "html_block"
_COMMENT_END = "-->"
_MARK_LINES = 2
"""The opening and closing lines of a complete fence."""
_CACHED_TEXTS = 16
"""Checks and task briefs read the same few documents again and again."""

_PARSER = MarkdownIt("commonmark").enable("table").disable("inline")
_HTML_PARSER = MarkdownIt("commonmark").enable("table").disable(["inline", _RAW_HTML])
"""Finds the fences in a comment or other raw HTML, where a page shows no fence."""


@dataclass(frozen=True, slots=True)
class _Fence:
    """One fence: its first line index and the index after its last line."""

    start: int
    stop: int
    unclosed: bool


def _read_fence(token: Token) -> _Fence:
    start, stop = token.map or (0, 0)
    complete = token.content.count("\n") + _MARK_LINES
    return _Fence(start, stop, stop - start != complete)


def _html_fences(block: Token) -> Iterator[_Fence]:
    """Yield the fences in raw HTML. An unclosed one leaves the line that ends the comment."""
    first = block.map[0] if block.map else 0
    lines = block.content.split("\n")
    for token in _HTML_PARSER.parse(block.content):
        if token.type == _FENCE:
            fence = _read_fence(token)
            ends_comment = fence.unclosed and _COMMENT_END in lines[fence.stop - 1]
            yield _Fence(first + fence.start, first + fence.stop - ends_comment, unclosed=False)


@lru_cache(maxsize=_CACHED_TEXTS)
def _fences(text: str) -> tuple[_Fence, ...]:
    """Return the fences in document order."""
    found: list[_Fence] = []
    for token in _PARSER.parse(text if text.endswith("\n") else f"{text}\n"):
        if token.type == _FENCE:
            found.append(_read_fence(token))
        elif token.type == _RAW_HTML:
            found.extend(_html_fences(token))
    return tuple(found)


def unclosed_fences(text: str) -> list[int]:
    """Return the line where each fence without a closing line opens."""
    return [fence.start + 1 for fence in _fences(text) if fence.unclosed]


def without_fences(text: str) -> str:
    """Blank the fenced code, also in comments and raw HTML, and keep the line numbers.

    Lines end only at a newline, as in the parser, so split the result with `split("\\n")`.
    """
    lines = text.split("\n")
    for fence in _fences(text):
        stop = min(fence.stop, len(lines))
        lines[fence.start : stop] = [""] * (stop - fence.start)
    return "\n".join(lines)
