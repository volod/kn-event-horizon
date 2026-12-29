"""A write whose apply stopped can stay without a receipt, because a merge refuses its plan."""

from pathlib import Path

import pytest

from tests.interchange.inventree.test_conflict_decisions import KN, Exchange


def _stopped(exchange: Exchange, value: str, *, landed: bool) -> None:
    """An apply that ends after its intent, before or after InvenTree has the value."""
    exchange.kn = value
    plan, method = exchange.plan(), "read" if landed else "write"
    kept = getattr(exchange.writer, method)

    def stop(*_: object) -> str:
        raise ConnectionError("stopped")

    setattr(exchange.writer, method, stop)
    with pytest.raises(ConnectionError):
        exchange.apply(plan)
    setattr(exchange.writer, method, kept)
    assert exchange.counterpart == (value if landed else KN)


@pytest.mark.parametrize("landed", [True, False])
def test_a_value_of_kn_is_no_owner_edit(tmp_path: Path, landed: bool) -> None:
    exchange = Exchange(tmp_path)
    _stopped(exchange, "Stopped", landed=landed)
    exchange.merge()
    exchange.kn = "Later"
    plan = exchange.plan()
    assert plan.conflicts == ()
    exchange.apply(plan)
    assert exchange.counterpart == "Later"


def test_a_write_that_did_not_land_is_planned_again(tmp_path: Path) -> None:
    exchange = Exchange(tmp_path)
    exchange.kn = "Stopped"
    plan = exchange.plan()
    _stopped(exchange, "Stopped", landed=False)
    (receipt,) = exchange.apply(plan).receipts
    assert receipt.outcome == "read_back_differs"
    again = exchange.plan()
    assert again.conflicts == ()
    exchange.apply(again)
    assert exchange.counterpart == "Stopped"


def test_an_edit_after_a_stopped_write_is_a_conflict(tmp_path: Path) -> None:
    exchange = Exchange(tmp_path)
    _stopped(exchange, "Stopped", landed=True)
    exchange.merge()
    exchange.edit("Owner Edit")
    assert [item.counterpart_value for item in exchange.plan().conflicts] == ["Owner Edit"]
