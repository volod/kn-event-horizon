"""The digest pattern of a JSON Schema file equals the shared one."""

import re
from pathlib import Path

from kn.keys.registry import DIGEST_PATTERN

ROOT = Path(__file__).parents[2]


def test_the_static_source_schema_uses_the_shared_digest_form() -> None:
    """A JSON Schema file cannot import the pattern, so its copies are compared here."""
    text = (ROOT / "src/kn/sources/config/crawler.schema.json").read_text(encoding="ascii")
    copies = re.findall(r'"pattern": "(\^\[0-9a-f\]\{64\}[^"]*)"', text)
    assert len(copies) == 2
    assert {item.replace("(?!\\\\n)", "") for item in copies} == {DIGEST_PATTERN}
