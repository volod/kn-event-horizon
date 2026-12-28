"""Refuse an accepted task record that leaves a finding without a fix or an owning task."""

import argparse
import logging
import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from kn.quality.markdown_fences import without_fences
from kn.quality.plan_integrity import PLAN_DOC
from kn.quality.plan_model import read_tasks
from kn.quality.project_root import discover_project_root
from kn.quality.record_index import RECORDS_DIR, RECORDS_INDEX, record_sequences, table_cells

_LOG = logging.getLogger(__name__)

FIRST_RECORD = "0169"
"""The first record with these outcomes; earlier ones describe a fix in other words."""
SECTION = "## Discovered work"

_ACCEPTED = re.compile(r"^Status: accepted\b", re.MULTILINE)
_CLOSED = re.compile(r"\W*(?:Fixed|False alarm)\b")
_TASK_ID = re.compile(r"`([a-z0-9]+(?:-[a-z0-9]+)+)`")
_BORDERS = re.compile(r"[:\-]+")
_NOTHING = "None."


def _section(text: str) -> list[str]:
    _, _, below = without_fences(text).partition(f"\n{SECTION}\n")
    return re.split(r"(?m)^## ", below)[0].split("\n")


def _rows(lines: list[str]) -> Iterator[list[str]]:
    """Yield the cells of each row below the delimiter of a table."""
    inside = False
    for line in lines:
        cells = table_cells(line)
        if inside and cells:
            yield cells
        inside = bool(cells) and (inside or all(map(_BORDERS.fullmatch, cells)))


def _known_ids(project_root: Path, texts: dict[str, str]) -> dict[str, set[str]]:
    """Return the task IDs that each record can name: of the plan, the index and other records."""
    shared = {task.identifier for task in read_tasks(project_root / PLAN_DOC)}
    index = project_root / RECORDS_INDEX
    shared |= set(_TASK_ID.findall(index.read_text(encoding="utf-8")))
    stated = {name: set(_TASK_ID.findall(text)) for name, text in texts.items()}
    return {
        name: shared.union(*(ids for other, ids in stated.items() if other != name))
        for name in texts
    }


def _record_findings(name: str, text: str, known: set[str]) -> list[str]:
    lines = _section(text)
    rows = list(_rows(lines))
    if not rows and any(line.strip() not in ("", _NOTHING) for line in lines):
        return [
            f"{RECORDS_DIR / name}: list each finding in the table of {SECTION}, or write None."
        ]
    return [
        f"{RECORDS_DIR / name}: {row[0]}: end with Fixed, False alarm or the ID of a known task"
        for row in rows
        if not _CLOSED.match(row[-1]) and not known.intersection(_TASK_ID.findall(row[-1]))
    ]


def outcome_findings(project_root: Path) -> list[str]:
    """Return every finding of an accepted record that nothing resolves."""
    directory = project_root / RECORDS_DIR
    texts = {
        name: (directory / name).read_text(encoding="utf-8")
        for name in record_sequences(project_root)
    }
    known = _known_ids(project_root, texts)
    return [
        finding
        for name, sequence in record_sequences(project_root).items()
        if sequence >= FIRST_RECORD and _ACCEPTED.search(texts[name])
        for finding in _record_findings(name, texts[name], known[name])
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the gate for the outcomes of discovered work."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="check the outcomes of discovered work")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    findings = outcome_findings(args.root.resolve() if args.root else discover_project_root())
    for finding in findings:
        _LOG.error("ERROR: %s", finding)
    _LOG.info("[record-outcomes] %d finding(s)", len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
