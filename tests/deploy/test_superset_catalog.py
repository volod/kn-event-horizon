"""The Ukrainian overlay of Superset and the compiler that puts it over the bundled catalog."""

import io
import sys
from pathlib import Path

import pytest
from babel.messages.catalog import Catalog
from babel.messages.pofile import read_po

ROOT = Path(__file__).resolve().parents[2]
SUPERSET = ROOT / "deploy" / "superset"


@pytest.fixture
def compiler(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(SUPERSET))
    import catalog

    yield catalog
    sys.modules.pop("catalog", None)


def _po(text: str) -> Catalog:
    return read_po(io.BytesIO(text.encode()), locale="uk")


UPSTREAM = """
msgid "Checked"
msgstr "\u041f\u0435\u0440\u0435\u0432\u0456\u0440\u0435\u043d\u043e"

#, fuzzy
msgid "Edit user"
msgstr "\u0420\u0435\u0434\u0430\u0433\u0443\u0432\u0430\u0442\u0438 \u0437\u0430\u043f\u0438\u0442"

msgid "Rows: %s"
msgstr "\u0420\u044f\u0434\u043a\u0438"

msgid "Missing"
msgstr ""
"""


def test_guesses_and_broken_texts_are_left_out_and_the_overlay_wins(compiler) -> None:
    overlay = _po('msgid "Edit user"\nmsgstr "A"\n\nmsgid "Checked"\nmsgstr "B"\n')
    entries = compiler.jed(compiler.merge(_po(UPSTREAM), overlay))["locale_data"]["superset"]
    assert {key: value for key, value in entries.items() if key} == {
        "Edit user": ["A"],
        "Checked": ["B"],
    }
    assert entries[""]["lang"] == "uk"


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ('msgid "Gone"\nmsgstr "A"\n', "does not use"),
        ('msgid "Rows: %s"\nmsgstr "A"\n', "incomplete"),
        ('msgid "Missing"\nmsgstr ""\n', "incomplete"),
    ],
)
def test_a_stale_or_incomplete_overlay_entry_stops_the_build(compiler, entry, message) -> None:
    with pytest.raises(ValueError, match=message):
        compiler.merge(_po(UPSTREAM), _po(entry))


def test_every_overlay_entry_is_complete(compiler) -> None:
    overlay = compiler.load(SUPERSET / "uk.po")
    broken = [entry.id for entry in overlay if entry.id and not compiler.complete(entry)]
    assert len(overlay) > 100 and broken == []
