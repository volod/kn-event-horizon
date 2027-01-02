"""Source language metadata and optional translations survive display selection."""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from kn.i18n.data import SourceText, TextVariant, select_text
from tests.e2e.support import FIXTURES, LOCALES, write_json


@pytest.mark.parametrize("locale", LOCALES)
def test_source_text_acceptance(locale: str, e2e_artifacts: Path) -> None:
    records = json.loads((FIXTURES / "source-text.json").read_text("ascii"))
    evidence = []
    for record in records:
        source = SourceText(
            TextVariant(**record["original"]),
            tuple(TextVariant(**value) for value in record["translations"]),
        )
        before = asdict(source)
        selected = select_text(source, locale)
        expected = record["expected"][locale]
        variant = (
            source.original
            if expected == "original"
            else next(value for value in source.translations if value.language == expected)
        )
        assert selected.variant is variant, record["id"]
        assert selected.is_original == (expected == "original")
        assert selected.fallback == (variant.language.lower() != locale)
        assert asdict(source) == before
        # Round trips retain whitespace, combining characters, tags, and all provenance.
        restored = json.loads(json.dumps(before, ensure_ascii=True))
        assert restored["original"] == record["original"]
        assert restored["translations"] == record["translations"]
        evidence.append({"id": record["id"], "source": before, "selected": asdict(selected)})
    write_json(e2e_artifacts / locale / "data-selection.json", evidence)


def test_missing_data_translation_preserves_original_language() -> None:
    original = TextVariant("\u539f\u6587", "zh", "raw:untranslated")
    selected = select_text(SourceText(original), "uk")
    assert selected.variant is original and selected.fallback
    assert selected.variant.language == "zh"


def test_later_translation_does_not_replace_the_durable_original() -> None:
    original = TextVariant(
        "\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a", "ru", "raw:doc/rev:1"
    )
    source = SourceText(original)
    english = TextVariant("Source", "en", "human:review/2")
    translated = SourceText(source.original, (english,))
    assert select_text(source, "uk").variant is original
    assert select_text(translated, "uk").variant is english
    assert source.original is translated.original is original
    assert source.translations == ()
