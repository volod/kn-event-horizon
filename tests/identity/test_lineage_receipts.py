"""Lineage shows outbound exchange receipts and withholds other rights."""

from pathlib import Path

from kn.evidence.ranking import Audience
from kn.i18n import Translator
from kn.i18n.output import render_result
from kn.identity.lineage import lineage
from kn.interchange.sync.receipts import select_receipts
from tests.identity.lineage_fixtures import X1, build

PERMITTED = "permitted"


def _receipt(receipt_id: str, rights: str, field_id: str = "part.unit_price") -> dict[str, object]:
    return {
        "action": "update",
        "binding_version": "1",
        "class_id": "core.manufacturer_part",
        "counterpart_id": "fixture-counterpart",
        "counterpart_key": "part:1001",
        "field_id": field_id,
        "kn_id": X1,
        "outcome": "read_back_equal",
        "read_back_value": '"new"',
        "receipt_id": receipt_id,
        "recorded_at": "2026-06-03T14:00:00Z",
        "resource": "manufacturer_part",
        "rights": rights,
        "sync_state": "in_sync",
        "written_value": '"new"',
    }


def test_lineage_lists_a_permitted_receipt_and_counts_the_rest(tmp_path: Path) -> None:
    fixture = build(tmp_path)
    visible = _receipt("a" * 64, PERMITTED)
    hidden = _receipt("b" * 64, "owner_private")
    other = _receipt("c" * 64, PERMITTED, "part.package")
    audience = Audience(rights=frozenset({PERMITTED}))
    shown, withheld = select_receipts([hidden, other, visible], "part.unit_price", audience)
    assert shown == [visible]
    assert withheld == 1
    view = lineage(
        fixture.journal.state(),
        fixture.rows,
        X1,
        field_id="part.unit_price",
        audience=audience,
        receipts=shown,
        receipt_withheld=withheld,
    )
    assert view["receipts"] == [visible]
    assert view["withheld"]["receipts"] == 1
    assert "Outbound receipts: 1" in render_result(Translator(), "lineage", view)
