"""Refuse a known limitation of a current-state page that no open plan task owns."""

import argparse
import logging
import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from kn.quality.markdown_fences import without_fences
from kn.quality.plan_integrity import PLAN_DOC
from kn.quality.plan_model import read_tasks
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

CURRENT_DIR = Path("docs/impl/current")
CURRENT_INDEX = Path("docs/impl/current.md")

_HEADING = re.compile(r"^(#+) +(.*?)\s*$")
_LIMITS = re.compile(
    r"\b(?:limitations?|known (?:limits?|gaps?|issues?|problems?))\b", re.IGNORECASE
)
_ITEM = re.compile(r"(?m)^[-*+] ")
_TASK_ID = re.compile(r"`([a-z0-9]+(?:-[a-z0-9]+)+)`|plan\.md#([a-z0-9-]+)")
_SHOWN = 70


def _sections(text: str) -> Iterator[str]:
    """Yield the body of each section of limitations, with its subsections."""
    level, body = 0, list[str]()
    for line in [*without_fences(text).split("\n"), "# "]:
        heading = _HEADING.match(line)
        if heading and level and len(heading[1]) <= level:
            yield "\n".join(body)
            level = 0
        if heading and not level and _LIMITS.search(heading[2]):
            level, body = len(heading[1]), []
        elif level:
            body.append(line)


def _items(body: str) -> list[str]:
    """The list items of a section, or its prose when it has no list."""
    prose, *items = _ITEM.split(body)
    return [" ".join(item.split()) for item in items or [prose] if item.strip()]


def limit_findings(project_root: Path) -> list[str]:
    """Return every limitation that names no open task."""
    known = {task.identifier for task in read_tasks(project_root / PLAN_DOC)}
    pages = sorted((project_root / CURRENT_DIR).rglob("*.md"))
    index = project_root / CURRENT_INDEX
    return [
        f"{page.relative_to(project_root)}: {item[:_SHOWN]}: name the open task that owns this "
        "limitation, or move a true boundary to a section Boundaries"
        for page in [*([index] if index.is_file() else []), *pages]
        for body in _sections(page.read_text(encoding="utf-8"))
        for item in _items(body)
        if not known.intersection(first or second for first, second in _TASK_ID.findall(item))
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the gate for known limitations."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="check the owners of known limitations")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    findings = limit_findings(args.root.resolve() if args.root else discover_project_root())
    for finding in findings:
        _LOG.error("ERROR: %s", finding)
    _LOG.info("[known-limits] %d finding(s)", len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
