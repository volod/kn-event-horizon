"""An import leaves out only the records whose object was retired or reclassified."""

import logging
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from kn.engine import loader
from kn.engine.profile import deployed_contracts
from kn.identity import lifecycle
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import Change, Reclassification, ReviewDetails
from kn.identity.model import Restore, Retire, SourceKey
from kn.interchange.inventree.moves import open_moves
from kn.review.operator import listing
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.test_identity_lifecycle import REVIEWER
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.inventree.import_support import (
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite

PART, FAMILY = "core.manufacturer_part", "core.product_family"


class Imports:
    def __init__(
        self, engine: sa.Engine, profile: ProfileFile, caplog: pytest.LogCaptureFixture
    ) -> None:
        self.engine, self.profile, self.caplog = engine, profile, caplog
        self.data = profile.data_dir

    def run(self) -> dict[str, Any]:
        return run(self.profile, self.caplog)

    def skipped(self, result: dict[str, Any]) -> set[tuple[str, str]]:
        report = self.profile.report(result["archive_run_id"])
        return {(f"{row['resource']}:{row['key']}", row["reason"]) for row in _left(report)}

    def owner(self, key: str) -> str:
        state = Journal(self.data).state()
        return state.links(SourceKey(source=SOURCE, key=key))[-1].kn_id

    def change(self, value: Change) -> None:
        at = datetime.now(UTC)
        details = ReviewDetails(
            request_id=at.isoformat(), performed_at=at, reason="Fixture", evidence="archive:r"
        )
        with self.engine.begin() as connection:
            lifecycle.submit(
                connection, Journal(self.data), value, details, lambda: REVIEWER, lambda: at
            )

    def queue(self) -> list[dict[str, Any]]:
        resolver = ContractResolver.registered(deployed_contracts())
        with self.engine.begin() as connection:
            shown = listing(connection, self.data, resolver)["items"]
        assert isinstance(shown, list)
        return [item for item in shown if item["kind"].startswith("identity_")]

    def reject(self, item_id: str) -> None:
        resolver, journal = (
            ContractResolver.registered(deployed_contracts()),
            Journal(self.data),
        )
        with self.engine.begin() as connection:
            item = items(connection, resolver, journal)[item_id]
            review = request(item, None, outcome="reject")
            at = datetime.now(UTC)
            submit(connection, self.data, "fixture", resolver, review, lambda: ACTOR, lambda: at)

    def rebuilds_alike(self) -> None:
        before, journal = signature(self.engine), Journal(self.data).path.read_bytes()
        queue = self.queue()
        rebuild_all(self.engine, self.data)
        assert signature(self.engine) == before
        assert Journal(self.data).path.read_bytes() == journal
        assert self.queue() == queue


def _left(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [*report["skipped_objects"], *report["unread_values"]]


@pytest.fixture
def imports(
    import_engine: sa.Engine, instance_profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> Imports:
    caplog.set_level(logging.INFO)
    return Imports(import_engine, instance_profile, caplog)


def _reclassified(imports: Imports, key: str, entity_class: str, number: str) -> None:
    anchor = SourceKey(source="fixture:class", key=number)
    imports.change(
        Reclassification(kn_id=imports.owner(key), entity_class=entity_class, anchor=anchor)
    )


@pytest.mark.parametrize("settled", ["removed", "reclassified"])
def test_the_queue_names_what_settles_a_reclassified_part(
    imports: Imports, instance_site: InstanceSite, settled: str
) -> None:
    imports.run()
    record = "manufacturer_part:1"
    _reclassified(imports, record, FAMILY, "1")
    result = imports.run()
    assert result["status"] == "partial"
    assert (record, "object_reclassified") in imports.skipped(result)
    (item,) = imports.queue()
    details = item["details"]
    assert (item["kind"], item["state"]) == ("identity_drift", "open")
    assert details["objects"] == [{"kn_id": imports.owner(record), "class": FAMILY}]
    assert f"Remove {record} from {SOURCE}" in details["settled_by"]
    assert PART in details["settled_by"]
    imports.run()
    assert [row["item_id"] for row in imports.queue()] == [item["item_id"]], "asked once"
    imports.rebuilds_alike()

    if settled == "removed":
        imports.reject(item["item_id"])
        instance_site.delete("manufacturer_part", 1)
    else:
        _reclassified(imports, record, PART, "2")
    result = imports.run()
    assert "object_reclassified" not in {reason for _, reason in imports.skipped(result)}
    assert [row["state"] for row in imports.queue()] == ["rejected"] * (settled == "removed")
    assert open_moves(current_ledger(imports.profile)) == ()
    imports.rebuilds_alike()


def test_a_retired_document_without_a_binding_keeps_out_only_itself(
    imports: Imports, instance_site: InstanceSite
) -> None:
    page = "https://example.invalid/parts/1"
    instance_site.one("manufacturer_part", 1)["link"] = page
    imports.run()
    record = "manufacturer_part:1/link"
    document = imports.owner(record)
    imports.change(Retire(kn_id=document))
    instance_site.one("company", 1)["website"] = "https://changed.example"
    result = imports.run()
    assert (result["status"], result["error_code"]) == ("partial", None)
    assert ("manufacturer_part:1", "object_retired") in imports.skipped(result)
    assert imports.queue() == []
    imports.rebuilds_alike()

    imports.change(Restore(kn_id=document))
    assert imports.run()["status"] == "success"
    assert imports.owner(record) == document
    imports.rebuilds_alike()


@pytest.mark.parametrize("record", ["manufacturer_part:1", "manufacturer_part:1/link"])
def test_an_import_that_stopped_before_a_retirement_is_completed(
    imports: Imports,
    instance_site: InstanceSite,
    monkeypatch: pytest.MonkeyPatch,
    record: str,
) -> None:
    instance_site.one("manufacturer_part", 1)["link"] = "https://example.invalid/parts/1"
    with monkeypatch.context() as patch:
        patch.setattr(loader, "track", _stop)
        with pytest.raises(KeyboardInterrupt):
            imports.run()
    retired = imports.owner(record)
    imports.change(Retire(kn_id=retired))
    result = imports.run()
    assert (result["status"], result["error_code"]) == ("partial", None)
    assert not any(row["kn_id"] == retired for row in claims(imports.engine))
    imports.change(Restore(kn_id=retired))
    assert imports.run()["status"] == "success"
    assert any(row["kn_id"] == retired for row in claims(imports.engine))
    imports.rebuilds_alike()


def _stop(*_args: object, **_options: object) -> None:
    raise KeyboardInterrupt
