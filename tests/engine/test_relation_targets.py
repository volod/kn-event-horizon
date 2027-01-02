"""A source version keeps the relations that it had, also when its target arrives or leaves later."""

from typing import Any

from kn.evidence.store import evidence_tables
from kn.identity.model import Retire
from tests.engine.test_mapped_run import RECORDS
from tests.engine.test_recapture import source as source
from tests.engine.test_retired_records import Runs
from tests.engine.test_retired_records import runs as runs
from tests.engine.test_snapshot import rows

RELATION = "fixture.record.operated_by"
TARGET = {**RECORDS[0], "rev": "1"}
RELATED = {**RECORDS[1], "rev": "1"}
OTHER = {**RELATED, "id": "sat-9", "name": "Other", "code": "S9", "operator": None}
UNRESOLVED = ["relation_unresolved"]


def _named(runs: Runs) -> None:
    runs.profile.config["mapping"]["version_field"] = "rev"
    runs.profile.save()


def _targets(runs: Runs) -> list[str]:
    claims = rows(runs.engine, evidence_tables()["claims"], "claim_key")
    return [str(row["value_kn_id"]) for row in claims if row["field_id"] == RELATION]


def _ended(result: dict[str, Any]) -> tuple[str, list[str]]:
    return result["status"], result["quality"]["conditions"]


def test_a_target_that_arrives_late_is_related_by_the_next_version(runs: Runs) -> None:
    _named(runs)
    runs.states(RELATED)
    assert _ended(runs.fetch()) == ("partial", UNRESOLVED)
    runs.states(RELATED, TARGET)
    assert _ended(runs.fetch()) == ("partial", UNRESOLVED)
    assert _targets(runs) == []
    runs.states({**RELATED, "rev": "2"}, TARGET)
    assert _ended(runs.fetch()) == ("success", [])
    assert _targets(runs) == [runs.owner("op-1")]
    runs.rebuilds_alike()


def test_a_target_that_is_retired_stops_no_later_run(runs: Runs) -> None:
    _named(runs)
    runs.states(TARGET, RELATED)
    assert runs.fetch()["status"] == "success"
    target = runs.owner("op-1")
    runs.change(Retire(kn_id=target))
    runs.states(TARGET, RELATED, OTHER)
    assert runs.fetch()["status"] == "partial"
    assert _targets(runs) == [target] and runs.owner("sat-9")
    runs.rebuilds_alike()
