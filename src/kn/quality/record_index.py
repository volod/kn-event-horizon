"""Keep the task records index complete, in order, and right about the next unused sequence."""

import argparse
import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from kn.quality.doc_links import definitions, link_targets
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

RECORDS_DIR = Path("docs/impl/records")
RECORDS_INDEX = RECORDS_DIR / "README.md"
UNNUMBERED = (RECORDS_INDEX.name, "template.md")
COLUMNS = ("Sequence", "Task", "Record")

_RECORD_NAME = re.compile(r"([0-9]{4})-.+\.md")
_SEQUENCE = re.compile(r"[0-9]{4}")
_NEXT = re.compile(r"Next unused sequence is `([^`]*)`")
_CELL_BORDER = re.compile(r"(?<!\\)\|")
_DELIMITER = re.compile(r":?-+:?")
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)


@dataclass(frozen=True, slots=True)
class _Row:
    """One index row. The record is None unless the row links exactly one target."""

    line: int
    sequence: str
    record: str | None


def _names(project_root: Path) -> list[str]:
    paths = (project_root / RECORDS_DIR).glob("*.md")
    return sorted(path.name for path in paths if path.name not in UNNUMBERED)


def record_sequences(project_root: Path) -> dict[str, str]:
    """Return the sequence of each numbered record by file name, in name order."""
    matches = {name: _RECORD_NAME.fullmatch(name) for name in _names(project_root)}
    return {name: match[1] for name, match in matches.items() if match}


def next_sequence(project_root: Path) -> str:
    """Return the sequence after the highest one that a record uses."""
    used = record_sequences(project_root).values()
    return f"{max(map(int, used), default=0) + 1:04d}"


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in _CELL_BORDER.split(line.strip())[1:-1]]


def _without_fences(text: str) -> str:
    """Blank the fenced code blocks and keep the line numbers."""
    fenced = False
    kept: list[str] = []
    for line in text.splitlines():
        fence = line.lstrip().startswith("```")
        kept.append("" if fenced or fence else line)
        fenced ^= fence
    return "\n".join(kept)


def _visible_lines(text: str) -> list[str]:
    """Blank the comments and fenced code, and keep the line numbers."""
    shown = _COMMENT.sub(lambda comment: "\n" * comment[0].count("\n"), text)
    return _without_fences(shown).split("\n")


def _table_start(lines: list[str]) -> int | None:
    """Return the position of the first row below the header and delimiter of the index table."""
    for position, (header, delimiter) in enumerate(pairwise(lines)):
        borders = _cells(delimiter)
        if tuple(_cells(header)) == COLUMNS and len(borders) == len(COLUMNS):
            return position + 2 if all(map(_DELIMITER.fullmatch, borders)) else None
    return None


def _rows(lines: list[str]) -> Iterator[_Row]:
    """Yield every line with cells, in the index table or outside it."""
    known = definitions("\n".join(lines))
    for number, line in enumerate(lines, 1):
        cells = _cells(line)
        if not cells:
            continue
        link = cells[2] if len(cells) == len(COLUMNS) else ""
        targets = link_targets(link, known)
        yield _Row(number, cells[0], targets[0] if len(targets) == 1 else None)


def _split_rows(rows: list[_Row], start: int) -> tuple[list[_Row], list[_Row]]:
    """Return the unbroken rows from `start`, and the numbered rows outside the table."""
    below = [row for row in rows if row.line > start]
    table = [row for line, row in enumerate(below, start + 1) if row.line == line]
    stray = [row for row in rows if row not in table and _SEQUENCE.fullmatch(row.sequence)]
    return table, stray


def _record_findings(project_root: Path) -> list[str]:
    """Return the records without a sequence of their own."""
    sequences = record_sequences(project_root)
    findings = [
        f"{RECORDS_DIR / name}: name must be NNNN-<group>-<task-id>.md"
        for name in _names(project_root)
        if name not in sequences
    ]
    owners: dict[str, str] = {}
    for name, sequence in sequences.items():
        owner = owners.setdefault(sequence, name)
        if owner != name:
            findings.append(f"{RECORDS_DIR / name}: sequence {sequence} is already used by {owner}")
    return findings


def _row_findings(rows: list[_Row], sequences: dict[str, str]) -> list[str]:
    findings: list[str] = []
    seen: set[str] = set()
    previous = ""
    for row in rows:
        where = f"{RECORDS_INDEX}:{row.line}"
        if row.record is None:
            findings.append(f"{where}: row {row.sequence} must link one record")
        elif row.record not in sequences:
            findings.append(f"{where}: `{row.record}` is not a record in {RECORDS_DIR}")
        name = f"{where}: `{row.record}`" if row.record else f"{where}: row"
        if not _SEQUENCE.fullmatch(row.sequence):
            findings.append(f"{name} has no four-digit sequence: '{row.sequence}'")
            continue
        if sequences.get(row.record or "", row.sequence) != row.sequence:
            findings.append(f"{name} is listed as {row.sequence}")
        if row.sequence in seen:
            findings.append(f"{name} repeats sequence {row.sequence}")
        elif row.sequence < previous:
            findings.append(f"{name} is out of order: {row.sequence} follows {previous}")
        seen.add(row.sequence)
        previous = row.sequence
    return findings


def _next_findings(text: str, project_root: Path) -> list[str]:
    expected = next_sequence(project_root)
    stated = _NEXT.findall(text)
    if len(stated) != 1:
        return [f"{RECORDS_INDEX}: must state 'Next unused sequence is `{expected}`' once"]
    if stated[0] == expected:
        return []
    last = "".join(f" after `{name}`" for name in list(record_sequences(project_root))[-1:])
    return [f"{RECORDS_INDEX}: next unused sequence is `{stated[0]}`, expected `{expected}`{last}"]


def index_findings(project_root: Path) -> list[str]:
    """Return every disagreement between the record files and their index."""
    index = project_root / RECORDS_INDEX
    if not index.is_file():
        return [f"missing required document: {RECORDS_INDEX}"]
    lines = _visible_lines(index.read_text(encoding="utf-8"))
    start = _table_start(lines)
    if start is None:
        return [f"{RECORDS_INDEX}: no table with the columns {', '.join(COLUMNS)}"]
    rows, stray = _split_rows(list(_rows(lines)), start)
    sequences = record_sequences(project_root)
    listed = {row.record for row in rows}
    return (
        _record_findings(project_root)
        + _row_findings(rows, sequences)
        + [
            f"{RECORDS_INDEX}:{row.line}: `{row.record or row.sequence}` is outside the table"
            for row in stray
        ]
        + [
            f"{RECORDS_DIR / name}: no row in {RECORDS_INDEX}"
            for name in sequences
            if name not in listed
        ]
        + _next_findings("\n".join(lines), project_root)
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the records index gate."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="check the task records index")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    findings = index_findings(root)
    for finding in findings:
        _LOG.error("ERROR: %s", finding)
    _LOG.info("[record-index] %d finding(s)", len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
