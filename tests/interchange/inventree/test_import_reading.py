"""Listing, paging and archiving one instance without a database."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey
from kn.interchange.inventree.imports.acquire import Acquired, Request, acquire
from kn.interchange.inventree.imports.batch import IMPORT_BATCH, Collected, commit, committed, read
from kn.interchange.inventree.imports.fingerprint import content_token
from kn.interchange.inventree.imports.ledger import LedgerView
from kn.interchange.inventree.imports.rotation import (
    Rotation,
    Turn,
    keep_position,
    last_read,
    share,
)
from kn.interchange.inventree.imports.source import InstanceSource, admit
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.session import Connection, InstanceError
from kn.interchange.ledger.model import LedgerRows
from tests.archive.withdrawals import withdraw
from tests.interchange.inventree.import_support import SITE, SOURCE, enabled_config
from tests.interchange.inventree.instance_site import TOKEN, InstanceSite
from tests.interchange.inventree.snapshot_edits import target_profile

CODE = "c" * 64
EMPTY = LedgerView(())
PRICES = "/api/company/price-break/"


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
    assert instance_site.paths()[PRICES] == 3 + 3, "the pages of the first pass are dropped"


def test_a_delete_and_a_create_between_pages_never_lose_a_bound_object(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    """The count holds and no object repeats, so the pass counts as complete. The object that
    moved into the pages already read is skipped for this run; when bound, it is asked for."""
    prices = instance_site.objects["supplier_price_break"]
    skipped = prices[3]["pk"]

    def churn() -> None:
        instance_site.delete("supplier_price_break", prices[0]["pk"])
        instance_site.add("supplier_price_break", like=prices[-1]["pk"])

    instance_site.before = _on_page(2, PRICES, churn)
    bound = {"supplier_price_break": frozenset({str(skipped)})}
    acquired = _acquire(instance, _request(source, 3, bound=bound))
    listing = next(item for item in acquired.listings if item.resource == "supplier_price_break")
    assert listing.complete and str(skipped) not in listing.items
    assert ("supplier_price_break", str(skipped)) in acquired.lookups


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


def test_only_unbound_objects_are_asked_for_metadata(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    bound = {"company": frozenset({"1", "2", "77"}), "part": frozenset({"1", "2", "3", "4"})}
    acquired = _acquire(instance, _request(source, bound=bound))
    asked = {key for key in acquired.metadata if key[0] in bound}
    assert asked == {("company", "3"), ("company", "4")}
    assert {resource for resource, _ in acquired.metadata} == {
        "company",
        "manufacturer_part",
        "supplier_part",
        "attachment",
    }, "prices, parameters and templates have no binding to check"
    ((lost, reply),) = acquired.lookups.items()
    assert (lost, reply.exchange.status) == (("company", "77"), 404)


def test_bound_objects_take_turns_within_the_budget(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    """Only the resources whose metadata can hold a field take part, in one fixed order."""
    keys = {"manufacturer_part": 4, "attachment": 3, "company": 4, "part": 4}
    bound = {name: frozenset(map(str, range(1, count + 1))) for name, count in keys.items()}
    turns = [("manufacturer_part", str(key)) for key in range(1, 5)]
    turns += [("attachment", str(key)) for key in range(1, 4)]

    def read(after: tuple[str, str] | None, limit: int, *left: int) -> tuple[list[object], Turn]:
        budget = iter(left)
        rotation = Rotation(after, limit, lambda: next(budget, 1))
        acquired = _acquire(instance, _request(source, bound=bound, rotation=rotation))
        return list(acquired.turned), acquired.turn

    assert read(None, 3) == (turns[:3], Turn(7, 3))
    assert read(turns[2], 3) == (turns[3:6], Turn(7, 3))
    assert read(turns[5], 3) == ([turns[6], *turns[:2]], Turn(7, 3))
    assert read(turns[6], 100) == (turns, Turn(7, 7)), "nobody has two turns in one run"
    assert read(None, 5, 1, 0) == (turns[:2], Turn(7, 2)), "the budget ends the turn"
    assert read(None, 5, 0) == (turns[:1], Turn(7, 1)), "but one object is always read"
    assert Turn(7, 3).summary() == {"objects": 7, "read": 3, "runs": 3}
    # The object that was read last is gone, and one was added behind the next run.
    instance_site.delete("manufacturer_part", 2)
    assert read(("manufacturer_part", "2"), 2)[0] == turns[2:4]
    bound["manufacturer_part"] = frozenset()
    bound["attachment"] = frozenset({"1", "2", "3"})
    assert read(("manufacturer_part", "4"), 2)[0] == turns[4:6]


def test_parameters_take_turns_only_with_a_detail_that_kn_wrote(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    """The other parameters would only delay the edits in the metadata of parts."""
    bound = {
        "manufacturer_part": frozenset({"1"}),
        "parameter": frozenset({"1", "2", "3"}),
    }
    detailed = {"parameter": frozenset({"2", "3"})}
    part, second, third = (
        ("manufacturer_part", "1"),
        ("parameter", "2"),
        ("parameter", "3"),
    )

    def read(limit: int, left: int = 100, **changes: object) -> Acquired:
        rotation = Rotation(None, limit, lambda: left)
        changes = {"bound": bound, "detailed": detailed, "rotation": rotation, **changes}
        return _acquire(instance, _request(source, 1, **changes))

    whole = read(3)
    assert (list(whole.turned), whole.lookups) == ([part, second, third], {})
    assert whole.turn.summary() == {"objects": 3, "read": 3, "runs": 1}

    # An update cursor leaves the older parameters out. Each needs a second request, for what it
    # describes, within the same share.
    for item in instance_site.objects["parameter"]:
        item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
    since = {"parameter": datetime(2026, 12, 6, 9, tzinfo=UTC)}
    short = read(4, since=since)
    assert (list(short.turned), list(short.lookups)) == ([part, second], [second])
    assert short.turn.summary() == {"objects": 3, "read": 2, "runs": 3}
    assert list(read(5, since=since).turned) == [part, second, third]
    assert list(read(5, 1, since=since).turned) == [part], "one request is not enough"
    # A parameter that is gone has no metadata, and is not asked for again.
    instance_site.delete("parameter", 2)
    gone = read(5, since=since)
    assert list(gone.turned) == [part, second, third] and list(gone.lookups) == [third]


def test_the_position_of_the_turn_survives_or_starts_again(tmp_path: Path) -> None:
    assert (share(500), share(40), share(3)) == (50, 4, 1)
    assert last_read(tmp_path, "one") is None
    keep_position(tmp_path, "one", ("attachment", "12"))
    assert last_read(tmp_path, "one") == ("attachment", "12")
    assert last_read(tmp_path, "two") is None
    path = tmp_path / "exchange" / "one" / "metadata-position.json"
    for damaged in ("", "[]", '["attachment", "x"]', "{}", "[1", '["a", "1", "2"]', "null"):
        path.write_text(damaged, encoding="ascii")
        assert last_read(tmp_path, "one") is None


def test_part_and_offer_reads_ask_for_tags(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    bound = {"part": frozenset({"1", "99"}), "supplier_part": frozenset({"1"})}
    acquired = _acquire(instance, _request(source, bound=bound))
    parts = next(item for item in acquired.listings if item.resource == "part")
    offers = next(item for item in acquired.listings if item.resource == "supplier_part")
    assert parts.items["1"]["tags"] == ["KN-SEED-EVAL"]
    assert offers.items["1"]["tags"] == ["KN-SEED-OFFER"]
    asked = {
        (request.url.path, request.url.params.get("tags"))
        for request in instance_site.requests
        if request.url.path in {"/api/part/", "/api/company/part/", "/api/part/99/"}
    }
    assert ("/api/part/", "true") in asked
    assert ("/api/company/part/", "true") in asked
    assert ("/api/part/99/", "true") in asked
    assert acquired.lookups["part", "99"].exchange.status == 404


def test_a_resource_the_owner_does_not_allow_is_never_listed(
    instance: Instance, instance_site: InstanceSite
) -> None:
    config = enabled_config()
    config["access"]["adapter"]["resources"] = ["company", "stock"]
    narrow = admit(config, target_profile())
    _acquire(instance, _request(narrow))
    assert {path for path in instance_site.paths() if "metadata" not in path} == {"/api/company/"}


def test_an_update_cursor_lists_an_object_without_a_time_first(
    instance: Instance, source: InstanceSource, instance_site: InstanceSite
) -> None:
    parts = instance_site.objects["supplier_part"]
    for item in parts:
        item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
    since = {"supplier_part": datetime(2026, 12, 5, 9, tzinfo=UTC)}
    real = instance_site._page

    def page(resource: str, request: httpx.Request) -> httpx.Response:
        # PostgreSQL sorts a missing time before every other one when the newest comes first.
        if resource == "supplier_part":
            parts.sort(key=lambda item: item["updated"] or "9999", reverse=True)
            parts[-1]["updated"] = None if parts[-1]["pk"] == 1 else parts[-1]["updated"]
            parts.sort(key=lambda item: item["updated"] or "9999", reverse=True)
            request.url = request.url.copy_remove_param("ordering")
        return real(resource, request)

    instance_site._page = page  # type: ignore[method-assign]
    acquired = _acquire(instance, _request(source, 2, since=since))
    listing = next(item for item in acquired.listings if item.resource == "supplier_part")
    assert (sorted(listing.items), listing.complete) == (["1", "4", "5", "6"], False)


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


def test_an_import_of_many_responses_is_split_and_read_whole(
    tmp_path: Path, source: InstanceSource, instance: Instance, instance_site: InstanceSite
) -> None:
    for number in range(300):
        instance_site.add("attachment", like=1, link=f"https://example.com/kn-seed/{number}.pdf")
    archive, collected = _archived(tmp_path, source, instance, _request(source))
    parts = {item.batch.batch_id for item in archive.iter_metadata()}
    assert parts == {IMPORT_BATCH, "inventree-part-1-0001", "inventree-part-1-0002"}
    assert len(collected.items["attachment"]) == 303
    assert len(collected.metadata) == 321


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


def test_the_content_token_follows_only_what_kn_reads(
    tmp_path: Path, source: InstanceSource, instance: Instance, instance_site: InstanceSite
) -> None:
    def token(name: str, ledger: LedgerView = EMPTY) -> str:
        _, collected = _archived(tmp_path / name, source, instance, _request(source))
        return content_token(collected, ledger)

    for name in ("a", "b", "c", "d", "e"):
        (tmp_path / name).mkdir()
    first = token("a")
    instance_site.one("part", 1).update(in_stock=3.0, name="Renamed by the owner")
    instance_site.objects["parameter"].reverse()
    assert token("b") == first
    # Moving a manufacturer part to another internal part changes what its parameters describe.
    instance_site.one("manufacturer_part", 1)["part"] = 2
    moved = token("c")
    assert moved != first
    instance_site.metadata["part", 1] = {"kn": {"kn_id": "kn:copied"}}
    tagged = token("d")
    assert tagged != moved
    instance_site.one("part", 1)["tags"] = ["KN-SEED-EVAL", "changed"]
    assert token("e") != tagged


def test_an_empty_ledger_has_no_bound_key() -> None:
    assert isinstance(EMPTY.rows, LedgerRows)
    assert EMPTY.bound_keys() == {}
    assert EMPTY.last_writes(datetime.now(UTC) + timedelta(days=1)) == {}
