"""Validate relative links and Markdown heading anchors across project documentation."""

import argparse
import logging
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from urllib.parse import unquote

from kn.quality.markdown_sections import read_sections
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

_LINK = re.compile(r"\[(?:[^\]\n]|\n(?!\s*\n))*\]\(\s*([^)\s]+)\s*\)")
"""An inline link. Its text may wrap over lines but not continue past a blank line."""
_EXTERNAL = ("http://", "https://", "mailto:", "/")
_ROOT_DOCS = ("README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md")


def anchors(path: Path) -> set[str]:
    """Return every heading fragment, including numbered duplicate fragments."""
    return {section.anchor for section in read_sections(path)}


def documentation_files(project_root: Path) -> list[Path]:
    """Return checked documentation without depending on repository initialization."""
    files = [project_root / name for name in _ROOT_DOCS if (project_root / name).is_file()]
    docs = project_root / "docs"
    if docs.is_dir():
        files.extend(docs.rglob("*.md"))
    cursor = project_root / ".cursor"
    if cursor.is_dir():
        files.extend(cursor.rglob("*.mdc"))
    return sorted(set(files))


def _without_fences(text: str) -> str:
    """Blank the fenced code blocks and keep the line numbers."""
    fenced = False
    kept: list[str] = []
    for line in text.splitlines():
        fence = line.lstrip().startswith("```")
        kept.append("" if fenced or fence else line)
        fenced ^= fence
    return "\n".join(kept)


def relative_links(text: str) -> Iterator[tuple[int, str]]:
    """Yield the line and target of each non-external link outside fenced code blocks."""
    prose = _without_fences(text)
    for link in _LINK.finditer(prose):
        if not link[1].startswith(_EXTERNAL):
            yield prose.count("\n", 0, link.start(1)) + 1, unquote(link[1].strip("<>"))


def link_targets(text: str) -> list[str]:
    """Return the non-external link targets in Markdown text."""
    return [target for _, target in relative_links(text)]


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


def broken_links(project_root: Path) -> list[str]:
    """Return every broken relative file or heading target."""
    findings: list[str] = []
    known_anchors: dict[Path, set[str]] = {}
    for document in documentation_files(project_root):
        for number, target in relative_links(document.read_text(encoding="utf-8")):
            failure = _landing_failure(document, target, known_anchors)
            if failure:
                relative = document.relative_to(project_root)
                findings.append(f"{relative}:{number}: {failure} -> {target}")
    return findings


def main(argv: Sequence[str] | None = None) -> int:
    """Run the documentation-link gate."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="check relative documentation links")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    findings = broken_links(root)
    for finding in findings:
        _LOG.error("ERROR: %s", finding)
    _LOG.info("[doc-links] %d broken link(s)", len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
