"""The database cases that each production path needs after a task, and those of a milestone."""

SNAPSHOT = (
    "tests/engine/test_snapshot.py::test_snapshot_is_idempotent_and_offline_replay_restores_claims"
)
ROLLBACK = "tests/integration/test_identity.py::test_durable_append_survives_sql_rollback_and_retry"
REBUILD = (
    "tests/integration/test_rebuild.py"
    "::test_rebuild_from_empty_is_identical_and_loads_seeds_as_loader"
)
# Removed data stays removed after a stop, a repeat and a rebuild.
WITHDRAWAL = (
    "tests/integration/test_withdrawal_rebuild.py::test_a_withdrawal_has_one_effect",
    "tests/integration/test_withdrawal_rebuild.py"
    "::test_an_interrupted_sweep_is_completed_by_the_next_one",
)
# Below src/kn/, most specific prefix first. Keys, identity, deletion, the raw archive and the schema
# have recovery cases here, because a mistake there spreads into everything that is built later.
_SOURCE_CASES: dict[str, tuple[str, ...]] = {
    "keys/": (SNAPSHOT, "tests/integration/test_compact_key_storage.py"),
    "identity/matching/": (ROLLBACK, "tests/integration/test_identity_matching.py"),
    "identity/tracking/": (ROLLBACK, "tests/integration/test_identity_tracking.py"),
    "identity/lifecycle": (
        ROLLBACK,
        "tests/integration/test_identity_lifecycle.py::test_cli_merge_split_rebuild_and_reclassify",
    ),
    "identity/": (
        ROLLBACK,
        "tests/integration/test_identity_database.py::test_concurrent_sql_writers_mint_once_and_reject_unsupported_isolation",
    ),
    "review/": ("tests/integration/test_review_recovery.py",),
    "engine/claim_withdrawals.py": (SNAPSHOT, *WITHDRAWAL),
    "engine/kept_copies.py": (SNAPSHOT, *WITHDRAWAL),
    "engine/retention.py": (SNAPSHOT, *WITHDRAWAL),
    "engine/withdrawal_receipts.py": (SNAPSHOT, *WITHDRAWAL),
    "engine/packages/withdrawals.py": (SNAPSHOT, *WITHDRAWAL),
    "engine/": (SNAPSHOT,),
    "archive/": (SNAPSHOT, *WITHDRAWAL),
    "db/": (SNAPSHOT, "tests/integration/test_rebuild.py"),
    "contracts/": (REBUILD, "tests/integration/test_contract_governance.py"),
    "operations.py": (SNAPSHOT, REBUILD),
    "sources/": (
        SNAPSHOT,
        "tests/integration/test_source_catalogue.py::test_reapplying_changed_seeds_refuses_and_rolls_back_partial_inserts",
    ),
    "books/": ("tests/books/test_archive_load.py::test_scan_condition_survives_archive_replay",),
    "interchange/ledger/": ("tests/integration/test_exchange_ledger.py",),
    "interchange/sync/": ("tests/integration/test_exchange_sync.py",),
    "interchange/export/": ("tests/integration/test_stated_export.py",),
    "interchange/inventree/": (
        "tests/integration/test_inventree_import.py::test_the_catalogue_becomes_objects_and_private_claims",
    ),
    "interchange/": ("tests/integration/test_stated_corrections.py",),
    "supply/": (
        "tests/integration/test_supply.py::test_rows_are_idempotent_and_projections_refresh",
    ),
    "evidence/": (
        "tests/integration/test_evidence.py::test_a_key_stored_with_other_content_fails_the_whole_batch",
        "tests/integration/test_late_claims.py",
    ),
    "semantic/": ("tests/integration/test_semantic.py",),
    "domains/space/satcom/": ("tests/integration/test_satcom.py",),
}
BOUNDARIES = {
    **{f"src/kn/{prefix}": cases for prefix, cases in _SOURCE_CASES.items()},
    "contracts/": (REBUILD,),
    # A shared fixture can break every database test. Two cases show that the harness still works.
    "tests/conftest.py": (SNAPSHOT, ROLLBACK),
    "tests/integration/": (SNAPSHOT, ROLLBACK),
}
GROUP_CASES = ("tests/integration/test_integrity_history.py::test_durable_history",)

LIVE_CASES = (
    "tests/interchange/inventree/test_test_stack.py::test_two_captures_give_the_reviewed_digest",
    "tests/interchange/inventree/test_live_import.py::test_the_live_catalogue_imports_repeats_and_rebuilds",
    "tests/interchange/inventree/test_write_export_live.py::test_a_view_only_token_cannot_create",
    "tests/interchange/inventree/test_write_export_live.py::test_a_live_company_reads_back_and_a_second_apply_sends_nothing",
    "tests/interchange/inventree/test_write_export_live.py::test_a_live_apply_stopped_after_its_create_resumes_with_one_object",
)

# The service takes long to start, so no gate runs its test, also not make ci-release. The audit of a
# group that changed it runs the test, and a person can ask for it.
ON_REQUEST: dict[str, tuple[str, ...]] = {
    "test-superset": (
        "deploy/superset/",
        "scripts/shared/superset.sh",
        "src/kn/db/analyst.py",
        "src/kn/db/bi_metadata.py",
    ),
}

# Changes that the seeded InvenTree test stack checks at the milestone. Until then tests use scripted
# inputs.
_ADAPTER = "src/kn/interchange/inventree/"
LOCAL_ADAPTERS = {
    "test-inventree": (
        "interchange/inventree/profiles/",
        "deploy/versions.yaml",
        "scripts/shared/inventree",
        "tests/interchange/inventree/test_test_stack.py",
        "tests/interchange/inventree/test_live_import.py",
        "tests/interchange/inventree/test_write_export_live.py",
        *(
            _ADAPTER + name
            for name in (
                "access",
                "client",
                "contract_checks",
                "export/",
                "instance",
                "openapi",
                "profile",
                "release",
                "session",
                "snapshots",
                "upgrade",
            )
        ),
    )
}
