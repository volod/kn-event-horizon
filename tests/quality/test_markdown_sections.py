from pathlib import Path

from kn.quality.markdown_sections import read_sections


def test_sections_carry_line_ranges_leads_and_subsections(tmp_path: Path) -> None:
    document = tmp_path / "page.md"
    document.write_text("# Page\n\nIntro.\n\n## One\n\nText.\n\n### Deep\n\nMore.\n\n## Two\n")

    page, one, deep, two = read_sections(document)

    assert (page.start, page.end, page.lead) == (1, 13, "# Page\n\nIntro.")
    assert (one.start, one.end, one.lead) == (5, 11, "## One\n\nText.")
    assert one.text == "## One\n\nText.\n\n### Deep\n\nMore."
    assert (deep.level, deep.start, deep.end) == (3, 9, 11)
    assert (two.start, two.end, two.text) == (13, 13, "## Two")


def test_fenced_headings_are_ignored_and_duplicates_numbered(tmp_path: Path) -> None:
    document = tmp_path / "page.md"
    document.write_text("## Same\n\n```bash\n# comment\n```\n\n## Same\n")

    sections = read_sections(document)

    assert [section.anchor for section in sections] == ["same", "same-1"]
    assert "# comment" in sections[0].text


def test_document_without_headings_has_no_sections(tmp_path: Path) -> None:
    document = tmp_path / "page.md"
    document.write_text("Only text.\n")

    assert read_sections(document) == []


def test_a_section_keeps_its_fenced_text_and_line_numbers(tmp_path: Path) -> None:
    document = tmp_path / "page.md"
    fence = "````text\n```\n# one\n```\n# two\n````\n\n~~~\n# three\n~~~"
    document.write_text(f"# Page\f\n\n{fence}\n\n## Next\n")

    page, following = read_sections(document)

    assert page.lead == f"# Page\f\n\n{fence}"
    assert (following.title, following.start) == ("Next", 14)
