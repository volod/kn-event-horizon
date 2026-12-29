"""A mapped page with public identifiers, repeated and rebuilt from its archive."""

from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.contracts.sqlalchemy import metadata
from kn.identity import disjoint, store
from kn.identity.journal import Journal
from kn.identity.model import Link
from kn.identity.state import is_review
from tests.engine.conftest import ProfileFile, Site
from tests.engine.test_retired_records import FIRST, SECOND, Runs
from tests.engine.test_snapshot import invoke, rows
from tests.identity.fixtures import LEI

GTIN = "4006381333931"


def test_public_spellings_keep_one_holder_and_both_claims_through_rebuild(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    runs = Runs(engine, site, profile, caplog, tmp_path)
    profile.config["mapping"]["identifiers"] = [
        {
            "native": name,
            "namespace": namespace,
            "issuing_authority": name,
            "authority_level": "authoritative",
        }
        for name, namespace in (
            ("first", "organization.lei"),
            ("second", "lei"),
            ("short", "gtin"),
            ("long", "part.gtin"),
        )
    ]
    profile.config["quality"]["quarantine_limit"] = 2
    profile.save()
    runs.states(
        {**FIRST, "first": LEI.lower()},
        {**SECOND, "second": LEI},
        {**FIRST, "id": "part-1", "code": "P1", "short": GTIN},
        {**SECOND, "id": "part-2", "code": "P2", "long": "0" + GTIN},
        {**FIRST, "id": "bad", "code": "bad", "second": LEI, "short": "4006381333932"},
        {**SECOND, "id": "duplicate", "first": LEI.lower(), "second": LEI},
    )
    result = runs.fetch()
    assert result["quality"]["rules"] == {"value_invalid": 2}
    assert (result["status"], result["record_count"]) == ("partial", 4)
    one, two = runs.owner(), runs.owner("part-1")
    assert one == runs.owner("sat-2") != two == runs.owner("part-2")
    expected = sorted((owner, name) for owner in (one, two) for name in ("Sich-1", "Sich-2"))
    assert runs.names() == expected
    objects = metadata(store.contract()).tables["identity.objects"]
    before = rows(engine, objects, "kn_id")
    assert len(before) == 2
    history = Journal(tmp_path).read()
    assert {item.payload.record.key for item in history if isinstance(item.payload, Link)} == {
        "sat-1",
        "sat-2",
        "part-1",
        "part-2",
    }
    assert runs.fetch()["status"] == "not_modified"
    assert runs.replay(result["run_id"])["status"] == "skipped"
    assert runs.names() == expected
    assert Journal(tmp_path).read() == history
    runs.rebuilds_alike()
    assert rows(engine, objects, "kn_id") == before


def test_records_of_one_batch_that_contradict_each_other_ask_a_person(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pair = frozenset({"fixture.operator", "fixture.record"})
    monkeypatch.setattr(disjoint, "disjoint_pairs", lambda: {pair})
    runs = Runs(engine, site, profile, caplog, tmp_path)
    profile.config["mapping"]["identifiers"] = [
        {
            "native": "lei",
            "namespace": "lei",
            "issuing_authority": "lei",
            "authority_level": "authoritative",
        }
    ]
    profile.save()
    runs.states({**FIRST, "lei": LEI}, {**SECOND, "_class": "operator", "lei": LEI})
    for _ in range(2):
        result = invoke(profile, caplog, exit_code=1)
        assert (result["status"], result["error_code"]) == ("blocked", "integrity_lost")
        assert runs.names() == []
    (asked,) = (item for item in Journal(tmp_path).read() if is_review(item))
    assert asked.payload.record.key == "sat-2"
