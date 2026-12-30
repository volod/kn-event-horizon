"""Kept imports that said nothing new, after the withdrawal of the import that they repeat."""

import pytest

from kn.archive import Archive
from kn.engine.outcomes import RunFailure
from kn.identity.model import Merge, Retire
from kn.interchange.inventree.imports import apply
from tests.integration.recapture_support import Instance
from tests.interchange.inventree.import_support import claims, rebuild_all, run

OFFERS = "/api/company/part/"
OFFER = "supplier_part:6"
PRICES = ("supplier_price_break:9", "supplier_price_break:10")
PAGE = 2


def _short_pages(instance: Instance) -> None:
    """Let an update cursor stop before the end of a list."""
    instance.profile.config["access"]["pagination"]["page_size"] = PAGE
    instance.profile.save()


def _delete_offer(instance: Instance) -> None:
    for resource, _, key in (item.partition(":") for item in (*PRICES, OFFER)):
        instance.site.delete(resource, int(key))


def _change_offer(instance: Instance, packaging: str, day: int) -> None:
    changed = instance.site.one("supplier_part", 2)
    changed.update(packaging=packaging, updated=f"2026-12-{day} 10:00")


def _fail_to_load(instance: Instance, monkeypatch: pytest.MonkeyPatch) -> None:
    """A run that stops between its archive and its load."""

    def refuse(_archive: Archive, _source_id: str) -> None:
        raise RunFailure("integrity_lost")

    with monkeypatch.context() as patch:
        patch.setattr(apply, "check_retained_source", refuse)
        assert run(instance.profile, instance.caplog, exit_code=1)["status"] == "failed"


def _uses_cursor(instance: Instance) -> bool:
    """Whether the next run asks for the changed offers only."""
    before = len(instance.site.requests)
    instance.run()
    listings = [item for item in instance.site.requests[before:] if item.url.path == OFFERS]
    assert listings
    return all("ordering" in item.url.params for item in listings)


def test_a_deleted_offer_keeps_its_values_while_an_unloaded_import_states_them(
    instance: Instance,
) -> None:
    _short_pages(instance)
    first = instance.run()
    second = instance.run()
    assert second["status"] == "not_modified"
    before = {key: instance.stated(key) for key in (OFFER, *PRICES)}
    assert {run for found in before.values() for _, run in found.values()} == {first["run_id"]}
    _delete_offer(instance)
    _change_offer(instance, "Tape and reel", 10)
    assert instance.run()["claim_count"]
    ledger = instance.ledger()
    assert instance.sweep(until=1)["copies_loaded"] == 1
    for key, found in before.items():
        expected = {field: (value, second["run_id"]) for field, (value, _) in found.items()}
        assert instance.stated(key) == expected
    assert instance.ledger() == ledger
    journal = instance.journal()
    assert instance.sweep(until=1)["copies_loaded"] == 0
    assert instance.journal() == journal
    instance.rebuilds_give_the_same()
    instance.run()
    assert instance.run()["status"] == "not_modified"
    assert instance.stated(OFFER)
    instance.rebuilds_give_the_same()
    instance.sweep(until=2)
    assert not any(instance.stated(key) for key in before)
    instance.rebuilds_give_the_same()


def test_an_unloaded_import_with_other_content_adds_nothing(
    instance: Instance, monkeypatch: pytest.MonkeyPatch
) -> None:
    instance.run()
    offer = instance.site.one("supplier_part", 6)
    offer.update(pack_quantity="10", updated="2026-12-20 10:00")
    _fail_to_load(instance, monkeypatch)
    _delete_offer(instance)
    instance.run()
    instance.sweep(until=1)
    assert instance.stated(OFFER) == {}
    # The import states the prices as the withdrawn one did.
    assert all(map(instance.stated, PRICES))
    instance.rebuilds_give_the_same()


def test_a_run_after_a_deletion_was_noticed_adds_nothing(instance: Instance) -> None:
    instance.run()
    _delete_offer(instance)
    assert instance.run()["exchange"]["counterpart_missing"] == [OFFER]
    files = instance.journal(), instance.ledger()
    assert instance.run()["status"] == "not_modified"
    assert (instance.journal(), instance.ledger()) == files


def test_an_earlier_value_stays_with_the_newest_unloaded_import(instance: Instance) -> None:
    _short_pages(instance)
    instance.run()
    instance.run()
    newest = instance.run()
    assert newest["status"] == "not_modified"
    offer = instance.site.one("supplier_part", 6)
    offer.update(pack_quantity="10", updated="2026-12-20 10:00")
    changed = instance.run()
    # A rebuilt database knows the unloaded imports no better than the live one.
    rebuild_all(instance.engine, instance.profile.data_dir)
    instance.sweep(until=1)
    assert instance.values(OFFER, "offer.pack_quantity") == {
        "1": newest["run_id"],
        "10": changed["run_id"],
    }
    instance.rebuilds_give_the_same()
    # The earlier observation came last into the journal. It does not hide the current one.
    instance.sweep(until=3)
    assert instance.values(OFFER, "offer.pack_quantity") == {"10": changed["run_id"]}
    instance.rebuilds_give_the_same()


@pytest.mark.parametrize("change", ["merge", "retire"])
def test_an_identity_change_after_the_unloaded_import(instance: Instance, change: str) -> None:
    instance.run()
    second = instance.run()
    before = instance.stated(OFFER)
    _delete_offer(instance)
    instance.run()
    if change == "merge":
        instance.change(
            Merge(kn_id=instance.owner("company:4"), survivor=instance.owner("company:3"))
        )
    else:
        instance.change(Retire(kn_id=instance.owner(OFFER)))
    instance.sweep(until=1)
    if change == "merge":
        # The import names the supplier that it had then, as the withdrawn one did.
        expected = {field: (value, second["run_id"]) for field, (value, _) in before.items()}
        assert instance.stated(OFFER) == expected
    else:
        assert instance.stated(OFFER) == {}
    instance.rebuilds_give_the_same()


def test_one_complete_listing_ends_the_search_for_a_deleted_offer(
    instance: Instance, monkeypatch: pytest.MonkeyPatch
) -> None:
    if instance.profile.config["cursor"]["strategy"] == "snapshot_hash":
        return
    _short_pages(instance)
    instance.run()
    offer = instance.site.one("supplier_part", 6)
    prices = [instance.site.one("supplier_price_break", key) for key in (9, 10)]
    _delete_offer(instance)
    assert _uses_cursor(instance)
    instance.sweep(until=2)
    assert not instance.stated(OFFER)
    # A run that loaded nothing ends no search, although it listed every offer.
    _fail_to_load(instance, monkeypatch)
    assert not _uses_cursor(instance)
    assert _uses_cursor(instance)
    assert _uses_cursor(instance)
    instance.rebuilds_give_the_same()
    instance.site.objects["supplier_part"].append({**offer, "updated": "2026-12-20 10:00"})
    instance.site.objects["supplier_price_break"].extend(prices)
    assert _uses_cursor(instance)
    assert instance.stated(OFFER)
    instance.rebuilds_give_the_same()


def test_one_complete_listing_ends_the_search_for_a_lost_part_of_an_offer(
    instance: Instance,
) -> None:
    if instance.profile.config["cursor"]["strategy"] == "snapshot_hash":
        return
    _short_pages(instance)
    offer = instance.site.one("supplier_part", 6)
    offer.update(available=40.0, availability_updated="2026-12-16 08:30")
    instance.run()
    assert instance.stated(f"{OFFER}/stock")
    offer.update(available=0.0, availability_updated=None, updated="2026-12-20 10:00")
    instance.run()
    instance.sweep(until=2)
    assert claims(instance.engine) == []
    assert not _uses_cursor(instance)
    assert instance.stated(OFFER) and not instance.stated(f"{OFFER}/stock")
    assert _uses_cursor(instance)
    instance.rebuilds_give_the_same()
