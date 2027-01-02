"""InvenTree reads and writes carry decimals in the one exact text."""

from decimal import Decimal

from kn.interchange.inventree.export.http import _filters
from kn.interchange.inventree.export.remote import _one, plain
from kn.interchange.inventree.imports.wire import wire_value
from kn.interchange.inventree.mapping import FieldMapping
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.instants import UTC_CLOCK

CONTRACT = load(discover_project_root())
SPEC = CONTRACT.fields_by_id["parameter.max"]
LOW = Decimal("12345678901234567890.123456789012345671")
HIGH = Decimal("12345678901234567890.123456789012345672")


def test_export_reads_and_filters_carry_the_decimal_text() -> None:
    mapping = FieldMapping(native="maximum", field_id=SPEC.field_id, owner="kn")
    for value in (Decimal("1.50"), Decimal("1.500"), Decimal("15E-1")):
        assert plain(value) == "1.5"
        assert _filters({"x": value}, ("x",)) == {"x": "1.5"}
        assert _one(mapping, value) == "1.5"
    assert plain(LOW) != plain(HIGH)
    assert wire_value(Decimal("100.000"), SPEC, UTC_CLOCK) == "100"
