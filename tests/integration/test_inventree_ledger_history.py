"""An import and each rebuild accept a ledger whose fields were written and edited again."""

from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from kn.interchange.ledger import apply, project
from kn.interchange.ledger.contract import ledger_tables
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.ledger.series import observation_series
from kn.interchange.load import load
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Observation, Write
from kn.interchange.sync.receipts import latest_writes, receipt_reference
from kn.interchange.sync.session import Session
from tests.integration.harness import ROOT
from tests.integration.recapture_support import Instance
from tests.integration.recapture_support import instance as instance
from tests.interchange.inventree.import_support import INSTANCE, current_ledger, rebuild_all, rows
from tests.interchange.inventree.planted import PUBLISHED, Counterpart, bind
from tests.interchange.ledger_fixture import claim

LONG, PRICE = "part.description_long", "price.unit_price"
PART = "manufacturer_part"
FULL = pytest.mark.parametrize("instance", ["full"], indirect=True)


class _Kn:
    """KN as the writer of one instance, through the session that an apply uses."""

    def __init__(self, instance: Instance) -> None:
        self.session = Session(instance.profile.data_dir, INSTANCE, load(ROOT), claim("sync"))

    def write(self, binding: Binding, field_id: str, before: object, after: object) -> None:
        self.session.own(
            FieldOwner(
                INSTANCE, binding.resource, binding.class_id, field_id, "kn", "owner_private"
            )
        )
        target = (binding.resource, binding.counterpart_key, field_id)
        last = latest_writes(self.session.rows()).get(target)
        self.session.perform(
            Counterpart(),
            Write(
                binding,
                field_id,
                "kn",
                snapshot("0" if before is None else "1", before),
                snapshot("2", after),
                datetime.now(UTC),
                "owner_private",
                last_receipt=None if last is None else receipt_reference(last),
            ),
        )

    def edited(self, binding: Binding, kept: str, edit: str) -> None:
        """An apply records what the owner entered over the value of KN."""
        self.session.observe(
            Observation(
                binding,
                LONG,
                kept,
                kept,
                edit,
                kept,
                "owner_entered",
                "first_party",
                datetime.now(UTC),
            )
        )


def _stored(engine: sa.Engine) -> dict[str, list[dict[str, Any]]]:
    return {
        name: rows(engine, sa.select(table).order_by(*table.primary_key.columns))
        for name, table in ledger_tables().items()
    }


def _part(instance: Instance) -> Binding:
    (found,) = [
        row
        for row in current_ledger(instance.profile).bindings
        if (row.resource, row.counterpart_key, row.ended_at) == (PART, "1", None)
    ]
    return found


@FULL
def test_an_import_and_two_rebuilds_accept_repeated_writes_and_edits(instance: Instance) -> None:
    instance.run()
    kn, part = _Kn(instance), _part(instance)
    stated = instance.site.metadata
    kn.write(part, LONG, None, "A")
    kn.write(part, LONG, "A", "B")
    stated[PART, 1] = {"fields": {LONG: "B"}}
    instance.run()
    rebuild_all(instance.engine, instance.profile.data_dir)
    # The owner edits the value, a reviewer keeps the one of KN, and the owner enters it again.
    kn.edited(part, "B", "Edited")
    stated[PART, 1] = {"fields": {LONG: "Edited"}}
    instance.run()
    kn.write(part, LONG, "Edited", "B")
    kn.edited(part, "B", "Edited")
    series = observation_series({"price.currency": "USD", "price.quantity": "1"})
    offer = instance.owner("supplier_part:1")
    first = bind(
        instance.profile, "supplier_price_break", "core.price_observation", "91", offer, series
    )
    kn.write(first, PRICE, None, "0.42")
    kn.write(first, PRICE, "0.42", "0.55")
    kn.session.end(first, PUBLISHED)
    second = bind(
        instance.profile, "supplier_price_break", "core.price_observation", "92", offer, series
    )
    kn.write(second, PRICE, None, "0.55")
    instance.run()
    before = instance.journal(), instance.ledger()
    instance.run()
    assert (instance.journal(), instance.ledger()) == before, "a repeated import adds nothing"
    rebuild_all(instance.engine, instance.profile.data_dir)
    stored = _stored(instance.engine)
    instance.rebuilds_give_the_same()
    assert _stored(instance.engine) == stored
    assert len(stored["receipts"]) == 6
    states = {
        (row["field_id"], row["counterpart_value"]): row["sync_state"]
        for row in stored["field_sync"]
    }
    assert states == {
        (LONG, '"Edited"'): "counterpart_changed",
        (PRICE, '"0.55"'): "in_sync",
    }


@FULL
def test_a_changed_sync_row_is_loaded_only_by_a_rebuild(instance: Instance) -> None:
    instance.run()
    kn, part = _Kn(instance), _part(instance)
    kn.write(part, LONG, None, "A")
    rebuild_all(instance.engine, instance.profile.data_dir)
    kn.write(part, LONG, "A", "B")
    batch = project(current_ledger(instance.profile), load(ROOT))
    before = _stored(instance.engine)
    with (
        pytest.raises(LedgerError) as error,
        instance.engine.begin() as connection,
    ):
        apply(connection, batch)
    assert error.value.rule == "idempotency"
    assert _stored(instance.engine) == before
    rebuild_all(instance.engine, instance.profile.data_dir)
    (row,) = _stored(instance.engine)["field_sync"]
    assert row["counterpart_value"] == '"B"'
