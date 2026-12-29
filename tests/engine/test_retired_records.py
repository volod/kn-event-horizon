"""A retired object keeps out only its own record, and a restored one receives it again."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.engine import snapshot as snapshot_runner
from kn.evidence.store import evidence_tables
from kn.identity import lifecycle
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import Change, ReviewDetails
from kn.identity.model import Reclassify, Restore, Retire, SourceKey
from tests.engine.conftest import SOURCE, ProfileFile, Reply, Site, build_database
from tests.engine.test_mapped_run import configure
from tests.engine.test_snapshot import interrupt_run, invoke, rows
from tests.integration.test_identity_lifecycle import REVIEWER

NAME = "fixture.record.name"
FIRST = {"_class": "satellite", "id": "sat-1", "name": "Sich-1", "code": "S1"}
SECOND = {"_class": "satellite", "id": "sat-2", "name": "Sich-2", "code": "S2"}


class Runs:
    """The mapped fixture source with two satellites, and reviewed changes of their objects."""

    def __init__(
        self,
        engine: sa.Engine,
        site: Site,
        profile: ProfileFile,
        caplog: pytest.LogCaptureFixture,
        data: Path,
    ) -> None:
        self.engine, self.site, self.profile = engine, site, profile
        self.caplog, self.data = caplog, data
        configure(profile)

    def states(self, *records: dict[str, Any]) -> None:
        self.site.body = json.dumps({"records": records}).encode()

    def fetch(self) -> dict[str, Any]:
        return invoke(self.profile, self.caplog)

    def replay(self, run_id: str) -> dict[str, Any]:
        return invoke(self.profile, self.caplog, "--archive-run-id", run_id)

    def change(self, value: Change) -> str:
        at = datetime.now(UTC)
        details = ReviewDetails(
            request_id=at.isoformat(), performed_at=at, reason="Fixture", evidence="archive:r"
        )
        with self.engine.begin() as connection:
            event = lifecycle.submit(
                connection, Journal(self.data), value, details, lambda: REVIEWER, lambda: at
            )
        return event.event_id

    def owner(self, key: str = "sat-1") -> str:
        state = Journal(self.data).state()
        return state.links(SourceKey(source=SOURCE, key=key))[-1].kn_id

    def classes(self, kn_id: str) -> tuple[str, ...]:
        return Journal(self.data).state().classes.of(kn_id)

    def names(self) -> list[tuple[str, str]]:
        claims = rows(self.engine, evidence_tables()["claims"], "claim_key")
        return sorted(
            (row["kn_id"], row["value_text"]) for row in claims if row["field_id"] == NAME
        )

    def rebuilds_alike(self) -> None:
        def stored() -> list[Any]:
            return [
                rows(self.engine, evidence_tables()[name], *key)
                for name, *key in (
                    ("claims", "claim_key"),
                    ("canonical_facts", "fact_version_id"),
                    ("review_items", "item_id"),
                )
            ]

        before, journal = stored(), Journal(self.data).path.read_bytes()
        for _ in range(2):
            build_database(self.engine, self.data)
            assert stored() == before
            assert Journal(self.data).path.read_bytes() == journal


@pytest.fixture
def runs(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> Runs:
    return Runs(engine, site, profile, caplog, tmp_path)


def _retired(runs: Runs, first: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """Both satellites load, the first is retired, and the next page changes the second."""
    runs.states(FIRST, SECOND)
    assert runs.fetch()["status"] == "success"
    kept, retired = runs.owner("sat-2"), runs.owner()
    runs.change(Retire(kn_id=retired))
    runs.states(first, {**SECOND, "name": "Sich-2M"})
    return retired, kept, runs.fetch()


@pytest.mark.parametrize("first", [FIRST, {**FIRST, "name": "Sich-1M"}], ids=["same", "changed"])
def test_the_other_records_load_and_a_restored_object_gets_its_own_again(
    runs: Runs, first: dict[str, Any]
) -> None:
    retired, kept, result = _retired(runs, first)
    assert (result["status"], result["error_code"]) == ("partial", None)
    assert (result["record_count"], result["quarantine_count"]) == (1, 1)
    assert result["quality"]["rules"] == {"object_retired": 1}
    report = runs.data / "ingestion" / result["run_id"] / "quality-1.json"
    (left_out,) = json.loads(report.read_text(encoding="ascii"))["quarantined_records"]
    assert left_out["locator"] == "/records/0"
    others = [(kept, "Sich-2"), (kept, "Sich-2M")]
    assert runs.names() == sorted([(retired, "Sich-1"), *others])
    assert runs.fetch()["status"] == "not_modified"
    runs.rebuilds_alike()

    runs.change(Restore(kn_id=retired))
    assert runs.fetch()["status"] == "success", "the page did not change, but its record can load"
    assert runs.owner() == retired
    own = {(retired, "Sich-1"), (retired, first["name"])}
    assert runs.names() == sorted([*own, *others])
    assert runs.fetch()["status"] == "not_modified"
    runs.rebuilds_alike()


def test_a_replay_of_the_batch_that_left_the_record_out_gives_its_claims_once(runs: Runs) -> None:
    retired, _, result = _retired(runs, {**FIRST, "name": "Sich-1M"})
    assert runs.replay(result["run_id"])["status"] == "skipped"
    runs.change(Restore(kn_id=retired))
    assert runs.replay(result["run_id"])["status"] == "success"
    given = runs.names()
    assert given.count((retired, "Sich-1M")) == 1
    assert runs.replay(result["run_id"])["status"] == "skipped"
    assert runs.fetch()["status"] == "not_modified"
    assert runs.names() == given
    runs.rebuilds_alike()


def test_a_later_page_is_not_replaced_by_a_replay_of_an_earlier_one(runs: Runs) -> None:
    retired, _, earlier = _retired(runs, {**FIRST, "name": "Sich-1M"})
    runs.states({**FIRST, "name": "Sich-1N"}, SECOND)
    assert runs.fetch()["status"] == "partial"
    runs.change(Restore(kn_id=retired))
    assert runs.replay(earlier["run_id"])["status"] == "skipped"
    assert runs.fetch()["status"] == "success"
    assert (retired, "Sich-1N") in runs.names()
    runs.rebuilds_alike()


def test_a_restored_object_is_read_again_although_the_source_has_the_page(runs: Runs) -> None:
    runs.profile.config["access"]["conditional_requests"] = {"etag": True, "last_modified": False}
    runs.profile.save()
    runs.states(FIRST, SECOND)
    runs.fetch()
    retired = runs.owner()
    runs.change(Retire(kn_id=retired))
    runs.states({**FIRST, "name": "Sich-1M"}, SECOND)
    headers = {"Content-Type": "application/json", "ETag": '"page-2"'}
    page = Reply(body=runs.site.body, headers=headers)
    runs.site.routes["/snapshot"] = [page]
    assert runs.fetch()["status"] == "partial"
    runs.site.routes["/snapshot"] = [Reply(status=304, headers={"ETag": '"page-2"'})]
    assert runs.fetch()["status"] == "not_modified"
    assert runs.site.hits[-1][1]["if-none-match"] == '"page-2"'

    runs.change(Restore(kn_id=retired))
    runs.site.routes["/snapshot"] = [page]
    assert runs.fetch()["status"] == "success"
    assert "if-none-match" not in runs.site.hits[-1][1]
    assert (retired, "Sich-1M") in runs.names()
    runs.rebuilds_alike()


def test_a_restored_object_whose_record_left_the_page_causes_no_second_load(runs: Runs) -> None:
    runs.profile.config["access"]["conditional_requests"] = {"etag": True, "last_modified": False}
    runs.profile.config["quality"]["quarantine_limit"] = 2
    runs.profile.save()
    third = {**SECOND, "id": "sat-3", "name": "Sich-3", "code": "S3"}
    runs.states(FIRST, SECOND, third)
    runs.fetch()
    dropped, kept_out = runs.owner(), runs.owner("sat-2")
    for kn_id in (dropped, kept_out):
        runs.change(Retire(kn_id=kn_id))
    runs.states(FIRST, SECOND, {**third, "name": "Sich-3M"})
    assert runs.fetch()["status"] == "partial"
    runs.states(SECOND, {**third, "name": "Sich-3M"})
    headers = {"Content-Type": "application/json", "ETag": '"page-3"'}
    runs.site.routes["/snapshot"] = [Reply(body=runs.site.body, headers=headers)]
    assert runs.fetch()["status"] == "partial"
    runs.change(Restore(kn_id=dropped))
    journal = Journal(runs.data).path.read_bytes()
    assert runs.fetch()["status"] == "not_modified"
    assert runs.site.hits[-1][1]["if-none-match"] == '"page-3"'
    assert Journal(runs.data).path.read_bytes() == journal
    runs.change(Restore(kn_id=kept_out))
    assert runs.fetch()["status"] == "success", "the page still has the record of this one"
    runs.rebuilds_alike()


@pytest.mark.parametrize("restored", [False, True])
def test_a_load_that_stopped_before_the_retirement_ends_without_an_error(
    runs: Runs, monkeypatch: pytest.MonkeyPatch, restored: bool
) -> None:
    runs.states(SECOND)
    runs.fetch()
    runs.states(FIRST, {**SECOND, "name": "Sich-2M"})
    with monkeypatch.context() as patch:
        patch.setattr(snapshot_runner, "load_records", _stop_before_claims)
        with pytest.raises(KeyboardInterrupt):
            runs.fetch()
    retired = runs.owner()
    runs.change(Retire(kn_id=retired))
    if restored:
        runs.change(Restore(kn_id=retired))
    result = runs.fetch()
    assert (result["status"], result["error_code"]) == (
        ("success", None) if restored else ("partial", None)
    )
    assert ((retired, "Sich-1") in runs.names()) is restored
    runs.rebuilds_alike()
    if not restored:
        runs.change(Restore(kn_id=retired))
        runs.rebuilds_alike()


def _stop_before_claims(*given: Any, **options: Any) -> None:
    """Journal the identities of the batch and stop, as a crash between two records does."""
    from kn.engine import loader

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(loader, "track", interrupt_run)
        loader.load_records(*given, **options)


def test_a_record_that_states_an_ended_class_loads_and_gives_it_back(runs: Runs) -> None:
    runs.states(FIRST, SECOND)
    runs.fetch()
    first = runs.owner()
    runs.change(Reclassify(kn_id=first, added="fixture.operator", ended="fixture.record"))
    assert (first, "Sich-1") in runs.names(), "a reclassification moves no fact"
    runs.rebuilds_alike()
    assert runs.fetch()["status"] == "not_modified"
    assert runs.classes(first) == ("fixture.operator",)
    runs.states({**FIRST, "name": "Sich-1M"}, {**SECOND, "name": "Sich-2M"})
    result = runs.fetch()
    assert (result["status"], result["error_code"]) == ("success", None)
    assert runs.owner() == first
    assert (first, "Sich-1M") in runs.names()
    assert runs.classes(first) == ("fixture.operator", "fixture.record")
    runs.rebuilds_alike()
