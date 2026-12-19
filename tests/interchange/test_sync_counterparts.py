"""A second counterpart type needs its own profile and journal, never a contract change."""

from pathlib import Path

import pytest

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import AdapterProfile, SchemaSnapshot
from kn.interchange.ledger import project
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.load import load
from kn.interchange.sync.journal import Journal, exchange_journals
from kn.interchange.sync.model import JOURNAL_NAME, Observation
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import (
    BOUND,
    CLASS_ID,
    COUNTERPART,
    RECORDED,
    RESOURCE,
    claim,
    kn,
)

ROOT = Path(__file__).resolve().parents[2]
SECOND = "erp-fixture"
FIELD = "part.mpn"


def test_two_counterparts_bind_one_object_in_separate_journals(tmp_path: Path) -> None:
    catalog = load(ROOT)
    for counterpart, key in ((COUNTERPART, "part:1001"), (SECOND, "item:7")):
        session = Session(tmp_path, counterpart, catalog, claim("sync"))
        binding = Binding(
            counterpart,
            RESOURCE,
            CLASS_ID,
            key,
            kn("a1"),
            "1",
            BOUND,
            "active",
            "none",
            None,
            None,
            "permitted",
            claim("a1"),
        )
        session.bind(binding)
        session.own(FieldOwner(counterpart, RESOURCE, CLASS_ID, FIELD, "counterpart", "permitted"))
        session.observe(
            Observation(binding, FIELD, "a", "a", "b", None, "third_party", "first_party", RECORDED)
        )
        projected = project(session.rows(), catalog)
        assert [row["counterpart_id"] for row in projected["bindings"]] == [counterpart]
        assert len(session.claims()) == 1
    assert [journal.counterpart_id for journal in exchange_journals(tmp_path)] == sorted(
        (COUNTERPART, SECOND)
    )


def test_rebuild_skips_exchange_directories_that_are_not_journals(tmp_path: Path) -> None:
    session = Session(tmp_path, COUNTERPART, load(ROOT), claim("sync"))
    session.bind(
        Binding(
            COUNTERPART,
            RESOURCE,
            CLASS_ID,
            "part:1001",
            kn("a1"),
            "1",
            BOUND,
            "active",
            "none",
            None,
            None,
            "permitted",
            claim("a1"),
        )
    )
    exchange = tmp_path / "exchange"
    (exchange / "upgrade-check" / "run").mkdir(parents=True)
    (exchange / "inventree" / "plan").mkdir(parents=True)
    (exchange / "0113-audit").mkdir()
    (exchange / "0113-audit" / "baseline.xml").write_text("<testsuite/>\n", encoding="ascii")
    found = exchange_journals(tmp_path)
    assert [journal.counterpart_id for journal in found] == [COUNTERPART]
    assert found[0].path == exchange / COUNTERPART / JOURNAL_NAME


def test_a_ledger_under_an_invalid_counterpart_name_is_refused(tmp_path: Path) -> None:
    directory = tmp_path / "exchange" / "0113-audit"
    directory.mkdir(parents=True)
    (directory / JOURNAL_NAME).write_text("{}\n", encoding="ascii")
    with pytest.raises(ValueError, match="counterpart"):
        exchange_journals(tmp_path)
    with pytest.raises(ValueError, match="counterpart"):
        Journal(tmp_path, "0113-audit")


def test_a_counterpart_with_another_api_shape_diffs_through_its_own_profile() -> None:
    profile = AdapterProfile.model_validate(
        {
            "operations": [
                {"fields": ["code"], "filters": [], "operation": "read", "resource": "item"}
            ]
        }
    )
    before = SchemaSnapshot.model_validate(_snapshot("string", "cursor"))
    after = SchemaSnapshot.model_validate(_snapshot("integer", "cursor"))
    assert diff_schemas(before, before, profile).classification == "compatible"
    report = diff_schemas(before, after, profile)
    assert report.classification == "breaking"
    assert [item.change for item in report.changes] == ["field_retyped"]


def _snapshot(code_type: str, pagination: str) -> dict[str, object]:
    return {
        "api_version": "2026.1",
        "digest": "erp-reviewed",
        "resources": [
            {
                "operations": [
                    {
                        "authentication": "oauth2",
                        "fields": [{"name": "code", "type": code_type}],
                        "filters": [],
                        "method": "POST",
                        "operation": "read",
                        "pagination": pagination,
                        "path": "/rpc/item.read",
                    }
                ],
                "resource": "item",
            }
        ],
    }
