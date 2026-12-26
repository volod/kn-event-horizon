"""Split a Markdown document into heading sections with their line ranges."""

import re
from dataclasses import dataclass
from pathlib import Path

from kn.quality.markdown_fences import without_fences

_HEADING = re.compile(r"^(#{1,6}) (.+)$")


@dataclass(frozen=True, slots=True)
class Section:
    """One heading with its text, without trailing blank lines."""

    level: int
    title: str
    anchor: str
    start: int
    lead: str
    """The heading and the text before the next heading of any level."""
    text: str
    """The heading and everything below it, including its subsections."""

    @property
    def end(self) -> int:
        """Return the last line number of the section."""
        return self.start + self.text.count("\n")


def heading_anchor(title: str) -> str:
    """Return the common Git-host slug for one heading."""
    text = title.replace("`", "").strip().lower()
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


def _headings(text: str) -> list[tuple[int, int, str]]:
    """Return the line index, level, and title of each heading outside fenced code blocks."""
    found: list[tuple[int, int, str]] = []
    for index, line in enumerate(without_fences(text).split("\n")):
        matched = _HEADING.match(line)
        if matched:
            found.append((index, len(matched.group(1)), matched.group(2).strip()))
    return found


def _unique_anchor(title: str, used: set[str]) -> str:
    base = heading_anchor(title)
    anchor = base
    repeat = 0
    while anchor in used:
        repeat += 1
        anchor = f"{base}-{repeat}"
    used.add(anchor)
    return anchor


def read_sections(path: Path) -> list[Section]:
    """Return every section in document order, numbering duplicate anchors as Git hosts do."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    headings = _headings(text)
    used: set[str] = set()
    sections: list[Section] = []
    for position, (index, level, title) in enumerate(headings):
        following = headings[position + 1 :]
        lead_stop = following[0][0] if following else len(lines)
        stop = next((start for start, other, _ in following if other <= level), len(lines))
        sections.append(
            Section(
                level=level,
                title=title,
                anchor=_unique_anchor(title, used),
                start=index + 1,
                lead="\n".join(lines[index:lead_stop]).rstrip(),
                text="\n".join(lines[index:stop]).rstrip(),
            )
        )
    return sections
