"""Validate relative links, heading anchors and closed fences across project documentation."""

import argparse
import logging
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock, reference
from markdown_it.rules_inline import StateInline, image, link
from markdown_it.token import Token

from kn.quality.markdown_fences import unclosed_fences
from kn.quality.markdown_sections import read_sections
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

_EXTERNAL = ("http://", "https://", "mailto:", "/")
_ROOT_DOCS = ("README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md")
_DOC_DIRECTORIES = ("docs", "domains")

_UNDEFINED = "undefined_reference"
_POSITION = "position"
"""The token entry with the offset of a link target or label in the text of its block."""
_LABEL = re.compile(r"\[((?:\\.|[^\[\]\\])*)\]", re.DOTALL)
_INDEX = re.compile(r"[^\W_]_*(?:\[[^\[\]]*\])*\Z")
"""Text that makes the next bracket an index, as in `matrix[0][1]`. Emphasis marks alone do not."""
_FOOTNOTE = "[^"

type Definitions = Mapping[str, Mapping[str, Any]]
"""The link definitions of a document by normalized label. The first one of a label counts."""


def _definition(state: StateBlock, start: int, end: int, silent: bool) -> bool:
    """Read a definition, but leave a footnote to the paragraph rule."""
    if state.src.startswith(_FOOTNOTE, state.bMarks[start] + state.tShift[start]):
        return False
    return reference(state, start, end, silent)


def _located(rule: Callable[[StateInline, bool], bool]) -> Callable[[StateInline, bool], bool]:
    """Let a link or image rule note where the target of an inline link starts."""

    def located(state: StateInline, silent: bool) -> bool:
        start, known = state.pos, len(state.tokens)
        if not rule(state, silent):
            return False
        if not silent:
            opening = state.src.index("[", start)
            target = state.md.helpers.parseLinkLabel(state, opening) + len("](")
            while state.src[target : target + 1].isspace():
                target += 1
            token = next(t for t in state.tokens[known:] if t.type in ("link_open", "image"))
            token.meta[_POSITION] = target
        return True

    return located


def _undefined_reference(state: StateInline, silent: bool) -> bool:
    """Mark `[text][label]` and `[label][]` that the link rule refused for want of a definition."""
    start = state.pos
    if silent or state.src[start] != "[" or _INDEX.search(state.src[:start]):
        return False
    second = state.md.helpers.parseLinkLabel(state, start) + 1
    label = _LABEL.match(state.src, second) if second else None
    if label is None or label[0].startswith(_FOOTNOTE):
        return False
    name = label[1] or state.src[start + 1 : second - 1]
    state.pos = second
    follows = link(state, True)
    state.pos = start
    if follows or not name.strip():
        return False
    token = state.push(_UNDEFINED, "", 0)
    token.content = " ".join(name.split())
    token.meta[_POSITION] = second
    state.pos += 1
    return True


def _parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark", {"store_labels": True}).enable("table")
    parser.block.ruler.at("reference", _definition)
    parser.inline.ruler.at("link", _located(link))
    parser.inline.ruler.at("image", _located(image))
    parser.inline.ruler.after("link", _UNDEFINED, _undefined_reference)
    return parser


_PARSER = _parser()


def anchors(path: Path) -> set[str]:
    """Return every heading fragment, including numbered duplicate fragments."""
    return {section.anchor for section in read_sections(path)}


def documentation_files(project_root: Path) -> list[Path]:
    """Return checked documentation without depending on repository initialization."""
    files = [project_root / name for name in _ROOT_DOCS if (project_root / name).is_file()]
    for directory in _DOC_DIRECTORIES:
        files.extend((project_root / directory).rglob("*.md"))
    cursor = project_root / ".cursor"
    if cursor.is_dir():
        files.extend(cursor.rglob("*.mdc"))
    return sorted(set(files))


def _links(blocks: Sequence[Token]) -> Iterator[tuple[int, Token]]:
    """Yield each link, image and undefined reference with its line, in document order."""
    for block in blocks:
        for token in block.children or ():
            if block.map and _POSITION in token.meta:
                line = block.map[0] + block.content.count("\n", 0, token.meta[_POSITION])
                yield line + 1, token


def _project_target(href: str) -> str | None:
    """Return the readable target, or None for an external one."""
    return None if href.startswith(_EXTERNAL) else unquote(href)


def _token_target(token: Token) -> str | None:
    """Return the project target of a link or image. An undefined reference has none."""
    return _project_target(str(token.attrs.get("href") or token.attrs.get("src") or ""))


def definitions(text: str) -> Definitions:
    """Return the link definitions that references anywhere in the document can use."""
    environment: dict[str, Any] = {}
    _PARSER.parse(text, environment)
    found: Definitions = environment.get("references", {})
    return found


def link_targets(text: str, known: Definitions | None = None) -> list[str]:
    """Return the non-external link targets in Markdown text, in order.

    References use the definitions in the text and the `known` ones of its document.
    """
    blocks = _PARSER.parse(text, {"references": dict(known or {})})
    targets = (_token_target(token) for _, token in _links(blocks))
    return [target for target in targets if target]


def _landing_failure(
    document: Path,
    target: str,
    known_anchors: dict[Path, set[str]],
) -> str | None:
    path_part, _, anchor = target.partition("#")
    resolved = (document.parent / path_part).resolve() if path_part else document.resolve()
    if not resolved.is_file():
        return "missing file"
    if not anchor:
        return None
    if resolved not in known_anchors:
        known_anchors[resolved] = anchors(resolved)
    return None if anchor in known_anchors[resolved] else "missing anchor"


def _document_failures(
    document: Path, known_anchors: dict[Path, set[str]]
) -> Iterator[tuple[int, str]]:
    """Yield the line and description of each failure. A definition fails once, at its line."""
    environment: dict[str, Any] = {}
    text = document.read_text(encoding="utf-8")
    yield from ((line, "unclosed code fence") for line in unclosed_fences(text))
    blocks = _PARSER.parse(text, environment)
    defined = [*environment.get("references", {}).values(), *environment.get("duplicate_refs", [])]
    targets = [(entry["map"][0] + 1, _project_target(entry["href"])) for entry in defined]
    for line, token in _links(blocks):
        if token.type == _UNDEFINED:
            yield line, f"missing definition -> {token.content}"
        elif "label" not in token.meta:
            targets.append((line, _token_target(token)))
    for line, target in targets:
        failure = _landing_failure(document, target, known_anchors) if target else None
        if failure:
            yield line, f"{failure} -> {target}"


def broken_links(project_root: Path) -> list[str]:
    """Return every broken relative target, undefined reference and unclosed code fence."""
    known_anchors: dict[Path, set[str]] = {}
    return [
        f"{document.relative_to(project_root)}:{line}: {failure}"
        for document in documentation_files(project_root)
        for line, failure in sorted(_document_failures(document, known_anchors))
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the documentation-link gate."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        description="check relative documentation links and code fences"
    )
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    findings = broken_links(root)
    for finding in findings:
        _LOG.error("ERROR: %s", finding)
    _LOG.info("[doc-links] %d finding(s)", len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
