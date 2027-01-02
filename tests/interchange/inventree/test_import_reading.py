"""Listing, paging and archiving one instance without a database."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey
from kn.interchange.inventree.imports.acquire import Acquired, Request, acquire
from kn.interchange.inventree.imports.batch import IMPORT_BATCH, Collected, commit, committed, read
from kn.interchange.inventree.imports.rotation import (
    Rotation,
)
from kn.interchange.inventree.imports.source import InstanceSource, admit
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.session import Connection, InstanceError
from tests.archive.withdrawals import withdraw
from tests.interchange.inventree.import_support import SITE, SOURCE, enabled_config
from tests.interchange.inventree.instance_site import TOKEN, InstanceSite
from tests.interchange.inventree.snapshot_edits import target_profile

CODE = "c" * 64
PRICES = "/api/company/price-break/"
OFFERS = "/api/company/part/"


@pytest.fixture
def source() -> InstanceSource:
    return admit(enabled_config(), target_profile())


@pytest.fixture
def instance(tmp_path: Path, source: InstanceSource) -> Instance:
    token = tmp_path / "token"
    token.write_text(TOKEN + "\n", encoding="ascii")
    token.chmod(0o600)
    return Instance(
        instance_id=source.instance_id,
        source_id=SOURCE,
        url=SITE,
        ca_file=None,
        token_file=token,
        timeout_seconds=5,
        max_response_bytes=1_000_000,
        retention_days=30,
        config_sha256=source.config_digest,
    )


def _request(source: InstanceSource, size: int = 100, **changes: object) -> Request:
    everything = Rotation(after=None, limit=100, remaining=lambda: 100)
    values = {"bound": {}, "since": {}, "zone": source.zone, "rotation": everything, **changes}
    return Request(source.adapter, source.resources, size, **values)  # type: ignore[arg-type]


def _acquire(instance: Instance, request: Request) -> Acquired:
    with Connection(instance) as connection:
        return acquire(connection, request)


def _on_page(number: int, path: str, edit: Callable[[], None]) -> Callable[[httpx.Request], None]:
    """Edit the instance just before it answers one page of a list."""
    seen = 0

    def before(request: httpx.Request) -> None:
        nonlocal seen
        if request.url.path == path:
            seen += 1
            if seen == number:
                edit()

    return before


def test_a_list_that_changes_between_pages_is_read_again(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    def delete() -> None:
        instance_site.objects["supplier_price_break"].pop(0)

    instance_site.before = _on_page(2, PRICES, delete)
    acquired = _acquire(instance, _request(source, 3))
    prices = next(item for item in acquired.listings if item.resource == "supplier_price_break")
    assert prices.complete and len(prices.items) == 9
    assert instance_site.paths()[PRICES] == 2 + 3, "the pages of the first pass are dropped"


@pytest.mark.parametrize("created", [False, True], ids=["deleted", "replaced"])
@pytest.mark.parametrize("size", [1, 3])
@pytest.mark.parametrize("since", [None, datetime(2026, 3, 1, tzinfo=UTC)], ids=["full", "cursor"])
def test_an_object_that_moves_between_two_pages_is_never_skipped(
    instance: Instance,
    source: InstanceSource,
    instance_site: InstanceSite,
    since: datetime | None,
    size: int,
    created: bool,
) -> None:
    """A delete moves the later objects forward, and a create beside it keeps the count."""
    offers = instance_site.objects["supplier_part"]
    while len(offers) < 7:
        instance_site.add("supplier_part", like=offers[-1]["pk"])
    for number, item in enumerate(offers):
        item["updated"] = f"2026-03-{20 - number:02d} 10:00"
    kept = {str(item["pk"]) for item in offers[1:]}

    def churn() -> None:
        instance_site.delete("supplier_part", offers[0]["pk"])
        if created:
            instance_site.add("supplier_part", like=offers[-1]["pk"], updated="2026-03-31 10:00")

    instance_site.before = _on_page(2, OFFERS, churn)
    cursors = {} if since is None else {"supplier_part": since}
    acquired = _acquire(instance, _request(source, size, since=cursors))
    listing = next(item for item in acquired.listings if item.resource == "supplier_part")
    assert listing.items.keys() >= kept and (since is not None or listing.complete)


def test_changes_that_keep_every_count_hide_no_object(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    """The instance sorts by name, so a new object can stand on a page that was already read."""
    offers = instance_site.objects["supplier_part"]
    while len(offers) < 7:
        instance_site.add("supplier_part", like=offers[-1]["pk"])
    kept = {str(item["pk"]) for item in offers[2:]}

    def replace_two_read_ones() -> None:
        for item in offers[:2]:
            instance_site.delete("supplier_part", item["pk"])
            instance_site.add("supplier_part", like=offers[-1]["pk"])
        instance_site.before = _on_page(1, OFFERS, replace_an_unread_one)

    def replace_an_unread_one() -> None:
        offers.insert(0, instance_site.add("supplier_part", like=offers[-1]["pk"]))
        del offers[-2:]

    instance_site.before = _on_page(2, OFFERS, replace_two_read_ones)
    acquired = _acquire(instance, _request(source, 3))
    listing = next(item for item in acquired.listings if item.resource == "supplier_part")
    assert listing.complete and listing.items.keys() >= kept


def test_a_list_that_repeats_one_object_and_hides_another_is_not_complete(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    """Equal sort keys can come back in another order for each page, with the same count."""

    def shuffle(request: httpx.Request) -> None:
        if request.url.path == PRICES:
            instance_site.objects["supplier_price_break"].reverse()

    instance_site.before = shuffle
    with pytest.raises(InstanceError, match="integrity_lost") as refused:
        _acquire(instance, _request(source, 4))
    assert "supplier_price_break" in refused.value.hint


def test_a_resource_the_owner_does_not_allow_is_never_listed(
    instance: Instance, instance_site: InstanceSite
) -> None:
    config = enabled_config()
    config["access"]["adapter"]["resources"] = ["company", "stock"]
    narrow = admit(config, target_profile())
    _acquire(instance, _request(narrow))
    assert {path for path in instance_site.paths() if "metadata" not in path} == {"/api/company/"}


@pytest.mark.parametrize(
    "body",
    [
        b"[]",
        b"{}",
        b'{"count": 1, "results": [{"pk": "1"}], "next": null}',
        b'{"count": true, "results": [], "next": null}',
        b'{"count": 1, "results": [{"pk": 1, "price": NaN}], "next": null}',
        b"not json",
    ],
)
def test_a_body_with_another_shape_is_refused(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite, body: bytes
) -> None:
    instance_site.before = lambda request: (
        httpx.Response(200, content=iter([body])) if request.url.path == "/api/company/" else None
    )
    with pytest.raises(InstanceError, match="payload_invalid"):
        _acquire(instance, _request(source))


def test_an_answer_that_repeats_the_token_is_never_kept(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    instance_site.one("company", 1)["description"] = f"my token is {TOKEN}"
    with pytest.raises(InstanceError, match="payload_invalid"):
        _acquire(instance, _request(source))


def _key() -> BatchKey:
    return BatchKey(domain="microelectronics", source_id=SOURCE, run_id="r1", batch_id=IMPORT_BATCH)


def _archived(
    tmp_path: Path, source: InstanceSource, instance: Instance, request: Request
) -> tuple[Archive, Collected]:
    archive = Archive(tmp_path / "archive")
    archive.root.mkdir(exist_ok=True)
    assert not committed(archive, _key())
    acquired = _acquire(instance, request)
    commit(archive, _key(), 1, source, instance, acquired, {"version": "1.7.6"}, CODE)
    assert committed(archive, _key())
    return archive, read(archive, _key())


def test_the_archive_gives_back_what_the_instance_said(
    tmp_path: Path, source: InstanceSource, instance: Instance, instance_site: InstanceSite
) -> None:
    instance_site.metadata["part", 2] = {"kn": {"kn_id": "kn:copied"}, "other": 1}
    bound = {"company": frozenset({"77"})}
    _, collected = _archived(tmp_path, source, instance, _request(source, 3, bound=bound))
    assert collected.config == source.config
    assert collected.adapter == source.adapter
    assert {name: len(items) for name, items in collected.items.items()} == {
        name: len(items) for name, items in instance_site.objects.items()
    }
    price = collected.items["supplier_price_break"]["5"]
    assert str(price.native["price"]) == "0.01", "a price is an exact decimal"
    assert price.pointer.startswith("/results/")
    assert collected.metadata["part", "2"]["kn"] == {"kn_id": "kn:copied"}
    assert list(collected.missing) == [("company", "77")]
    assert len(collected.complete) == 10


def test_a_withdrawn_page_leaves_its_objects_out(
    tmp_path: Path, source: InstanceSource, instance: Instance, instance_site: InstanceSite
) -> None:
    archive, collected = _archived(tmp_path, source, instance, _request(source))
    capture = collected.items["company"]["1"].capture
    withdraw(archive, capture.record_id)
    again = read(archive, _key())
    assert "company" not in again.items and len(again.items["part"]) == 4
    withdraw(archive, collected.manifest.record_id)
    with pytest.raises(ArchiveError, match="capture_tombstoned"):
        read(archive, _key())


@pytest.mark.parametrize("kind", ["page", "metadata", "lookup", "turn"])
def test_a_response_withdrawn_after_the_read_is_noticed(
    kind: str,
    tmp_path: Path,
    source: InstanceSource,
    instance: Instance,
    instance_site: InstanceSite,
) -> None:
    bound = {"company": frozenset({"77"}), "attachment": frozenset({"1"})}
    archive, collected = _archived(tmp_path, source, instance, _request(source, bound=bound))
    assert not collected.withdrawn_since(archive)
    capture = next(item for item in collected.responses if item.key.startswith(f"{kind}."))
    withdraw(archive, capture.record_id)
    assert collected.withdrawn_since(archive)
    assert not read(archive, _key()).withdrawn_since(archive)
