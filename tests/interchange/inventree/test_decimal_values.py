"""InvenTree reads and writes carry decimals in the one exact text and refuse hostile sizes."""

from decimal import Decimal

import pytest

from kn.interchange.inventree.export.http import _filters
from kn.interchange.inventree.export.remote import _one, plain
from kn.interchange.inventree.imports.fingerprint import _text as token_text
from kn.interchange.inventree.imports.pages import document
from kn.interchange.inventree.imports.wire import wire_value
from kn.interchange.inventree.mapping import FieldMapping
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.instants import UTC_CLOCK

CONTRACT = load(discover_project_root())
SPEC = CONTRACT.fields_by_id["parameter.max"]
LOW = Decimal("12345678901234567890.123456789012345671")
HIGH = Decimal("12345678901234567890.123456789012345672")
HOSTILE = (b'{"x": 1e999999999}', b'{"x": 1e99999999999999999}', b'{"x": 1e-999999999}')


def test_content_tokens_read_one_decimal_text() -> None:
    assert token_text([Decimal("1.50"), Decimal("1.5")]) == ["1.5", "1.5"]
    assert token_text(LOW) != token_text(HIGH)


@pytest.mark.parametrize("body", HOSTILE)
def test_a_hostile_exponent_is_ignored_and_tokens_stay_small(body: bytes) -> None:
    value = document(body)["x"]
    # A ValueError is what the statement reader ignores and reports.
    with pytest.raises(ValueError):
        wire_value(value, SPEC, UTC_CLOCK)
    token = token_text(value)
    assert len(repr(token)) < 100
    assert token != token_text(document(body.replace(b"1e", b"2e"))["x"])


def test_a_hostile_exponent_has_one_token_however_it_is_written() -> None:
    def token(body: bytes) -> object:
        return token_text(document(body)["x"])

    assert token(b'{"x": 1e999999999}') == token(b'{"x": 10.0e999999998}')
    assert token(b'{"x": 1e-999999999}') == token(b'{"x": 0.10e-999999998}')


def test_export_reads_and_filters_carry_the_decimal_text() -> None:
    mapping = FieldMapping(native="maximum", field_id=SPEC.field_id, owner="kn")
    for value in (Decimal("1.50"), Decimal("1.500"), Decimal("15E-1")):
        assert plain(value) == "1.5"
        assert _filters({"x": value}, ("x",)) == {"x": "1.5"}
        assert _one(mapping, value) == "1.5"
    assert plain(LOW) != plain(HIGH)
    assert wire_value(Decimal("100.000"), SPEC, UTC_CLOCK) == "100"
