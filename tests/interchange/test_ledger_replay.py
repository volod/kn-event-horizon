"""Fixture replay preserves versions, keys and provenance, and rejects bad rows."""

from dataclasses import replace
from pathlib import Path

import pytest

from kn.interchange.ledger import project
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.keys import operation_key, plan_id
from kn.interchange.ledger.model import (
    ACTIONS,
    APPROVAL_DECISIONS,
    BINDING_STATUSES,
    CONFLICT_KINDS,
    LOSS_KINDS,
    OWNERS,
    PLAN_STATUSES,
    RECEIPT_OUTCOMES,
    REDIRECT_STATES,
    SYNC_STATES,
)
from kn.interchange.load import load
from tests.interchange.ledger_fixture import kn, representative

ROOT = Path(__file__).resolve().parents[2]
VERSIONS = ("base", "kn", "counterpart")


def test_fixture_replay_is_deterministic_and_covers_every_state() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    projected = _project(rows, catalog)
    assert projected == _project(rows, catalog)
    assert {row.status for row in rows.bindings} == set(BINDING_STATUSES)
    assert {row.redirect_state for row in rows.bindings} == set(REDIRECT_STATES)
    assert {row.sync_state for row in rows.sync} == set(SYNC_STATES)
    assert {row.status for row in rows.plans} == set(PLAN_STATUSES)
    assert {row.outcome for row in rows.receipts} == set(RECEIPT_OUTCOMES)
    assert {row.kind for row in rows.conflicts} == set(CONFLICT_KINDS)
    assert {row.decision for row in rows.approvals} == set(APPROVAL_DECISIONS)
    assert {row.action for row in rows.operations} == set(ACTIONS)
    assert {row.owner for row in rows.owners} == set(OWNERS)
    assert {row.loss_kind for row in rows.receipts if row.loss_kind} == set(LOSS_KINDS)


def test_projection_keeps_three_versions_and_idempotency_keys() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    projected = _project(rows, catalog)
    for sync in projected["field_sync"]:
        for prefix in VERSIONS:
            assert sync[f"{prefix}_version"]
            assert len(str(sync[f"{prefix}_hash"])) == 64
            assert sync[f"{prefix}_value"]
    for receipt in projected["receipts"]:
        sync = next(
            row
            for row in projected["field_sync"]
            if (row["binding_id"], row["field_id"]) == (receipt["binding_id"], receipt["field_id"])
        )
        for prefix in VERSIONS:
            assert receipt[f"{prefix}_version"] == sync[f"{prefix}_version"]
            assert receipt[f"{prefix}_hash"] == sync[f"{prefix}_hash"]
            assert receipt[f"{prefix}_value"] == sync[f"{prefix}_value"]
    stored = {row["idempotency_key"] for row in projected["plan_operations"]}
    assert stored == {operation_key(row) for row in rows.operations}
    assert len(stored) == len(rows.operations)
    assert {row["idempotency_key"] for row in projected["plans"]} == {
        plan_id(row) for row in rows.plans
    }
    changed = replace(rows.operations[0], after_hash="ab" * 32)
    assert operation_key(changed) == operation_key(rows.operations[0])


def test_an_approval_does_not_cover_a_corrected_payload() -> None:
    """The operation keeps its key, so only the digest that the approval binds shows the change."""
    catalog = load(ROOT)
    rows = representative(catalog)
    approved = {(row.counterpart_id, row.plan_version) for row in rows.approvals}
    index, operation = next(
        (index, row)
        for index, row in enumerate(rows.operations)
        if (row.counterpart_id, row.plan_version) in approved
    )
    corrected = replace(operation, after_hash="ab" * 32)
    operations = (*rows.operations[:index], corrected, *rows.operations[index + 1 :])
    with pytest.raises(LedgerError) as error:
        project(replace(rows, operations=operations), catalog)
    refused = {(item.location[0], item.location[-1], item.rule) for item in error.value.diagnostics}
    assert ("approvals", "target_digest", "version") in refused


def test_approvals_round_trip_provenance() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    projected = _project(rows, catalog)
    for approval in rows.approvals:
        _assert_provenance(projected["approvals"], approval.provenance, approval.target_digest)
        stored = next(
            row
            for row in projected["approvals"]
            if row["claim_key"] == approval.provenance.claim_key
        )
        assert stored["decision"] == approval.decision


def test_receipts_round_trip_provenance_and_verification() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    projected = _project(rows, catalog)
    source = next(
        row
        for row in rows.receipts
        if row.verification is not None and row.verification.attribution == "external"
    )
    external = next(
        row for row in projected["receipts"] if row["verification_attribution"] == "external"
    )
    assert source.verification is not None
    assert external["verification_ref"] == source.verification.ref
    assert external["verification_purpose"] == "workflow"
    assert external["claim_key"] == source.provenance.claim_key
    assert external["origin_uri"] == source.provenance.origin_uri
    assert any(row["written_version"] is None for row in projected["receipts"])
    assert any(row["outcome"] == "conflict" and row["conflict_id"] for row in projected["receipts"])


def _assert_provenance(stored_rows, provenance, target_digest: str) -> None:
    stored = next(row for row in stored_rows if row["claim_key"] == provenance.claim_key)
    assert stored["origin_uri"] == provenance.origin_uri
    assert stored["fetched_at"] == provenance.fetched_at
    assert stored["licence"] == provenance.licence
    assert stored["record_version"] == provenance.record_version
    assert stored["target_digest"] == target_digest


def test_replay_rejects_duplicate_active_bindings_and_bad_rows() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    extra = replace(rows.bindings[0], binding_version="9", kn_id=kn("a5"))
    _reject(replace(rows, bindings=(*rows.bindings, extra)), catalog, "duplicate_binding")
    receipt = rows.receipts[0]
    drifted = replace(receipt, base=replace(receipt.base, version="9"))
    _reject(replace(rows, receipts=(drifted, *rows.receipts[1:])), catalog, "version")
    sync = rows.sync[0]
    _reject(
        replace(
            rows, sync=(replace(sync, base=replace(sync.base, digest="0" * 64)), *rows.sync[1:])
        ),
        catalog,
        "hash",
    )
    _reject(
        replace(rows, bindings=(replace(rows.bindings[0], counterpart_key=""), *rows.bindings[1:])),
        catalog,
        "key",
    )
    owner = rows.owners[0]
    other = "counterpart" if owner.owner == "kn" else "kn"
    _reject(replace(rows, owners=(*rows.owners, replace(owner, owner=other))), catalog, "ownership")


def test_rejected_origin_hints_do_not_repeat_the_value() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    secret = "https://user:secret@example.test/fixture"
    binding = replace(
        rows.bindings[0], provenance=replace(rows.bindings[0].provenance, origin_uri=secret)
    )
    with pytest.raises(LedgerError) as error:
        project(replace(rows, bindings=(binding, *rows.bindings[1:])), catalog)
    assert error.value.rule == "provenance"
    assert "secret" not in error.value.hint
    assert secret not in str(error.value)


def _project(rows, catalog):
    try:
        return project(rows, catalog)
    except LedgerError as error:
        detail = "; ".join(f"{item.path} {item.rule} {item.hint}" for item in error.diagnostics)
        raise AssertionError(detail) from error


def _reject(rows, catalog, rule: str) -> None:
    with pytest.raises(LedgerError) as error:
        project(rows, catalog)
    assert error.value.rule == rule
