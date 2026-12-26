"""Production paths, their service-free suites and required transaction checks."""

# Shared storage, privilege, contract and journal changes take the full gate.
FULL = (
    "src/kn/quality/task_",
    "src/kn/quality/project_",
    "src/kn/quality/full_suite.py",
    "src/kn/db/",
    "src/kn/contracts/",
    "contracts/",
    "src/kn/operations.py",
)
UNITS = {
    "src/kn/quality/": "tests/quality",
    "src/kn/metadata.py": "tests/test_metadata.py",
    "src/kn/i18n/": "tests/i18n",
    "locales/": "tests/i18n",
}
SNAPSHOT = (
    "tests/engine/test_snapshot.py::test_snapshot_is_idempotent_and_offline_replay_restores_claims"
)
ROLLBACK = "tests/integration/test_identity.py::test_durable_append_survives_sql_rollback_and_retry"
# Most specific prefix first. Mapped domains also run the units in tests/<domain>.
BOUNDARIES = {
    "identity/matching/": (ROLLBACK, "tests/integration/test_identity_matching.py"),
    "identity/tracking/": (ROLLBACK, "tests/integration/test_identity_tracking.py"),
    "identity/lifecycle": (
        "tests/integration/test_identity_lifecycle.py::test_cli_merge_split_rebuild_and_reclassify",
    ),
    "identity/": (
        ROLLBACK,
        "tests/integration/test_identity_database.py::test_concurrent_sql_writers_mint_once_and_reject_unsupported_isolation",
    ),
    "review/": ("tests/integration/test_review_recovery.py",),
    "engine/": (SNAPSHOT,),
    "archive/": (SNAPSHOT,),
    "sources/": (
        SNAPSHOT,
        "tests/integration/test_source_catalogue.py::test_reapplying_changed_seeds_refuses_and_rolls_back_partial_inserts",
    ),
    "books/": ("tests/books/test_archive_load.py::test_scan_condition_survives_archive_replay",),
    "interchange/ledger/": ("tests/integration/test_exchange_ledger.py",),
    "interchange/sync/": ("tests/integration/test_exchange_sync.py",),
    "interchange/export/": ("tests/integration/test_interchange_observation_export.py",),
    "interchange/inventree/": (
        "tests/integration/test_inventree_import.py::test_the_catalogue_becomes_objects_and_private_claims",
    ),
    "interchange/": (
        "tests/integration/test_package_corrections.py::test_a_rebuild_restores_an_import_repeated_after_another_package",
    ),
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
GROUP_CASES = ("tests/integration/test_integrity_history.py::test_durable_history",)

LIVE_CASES = (
    "tests/interchange/inventree/test_test_stack.py::test_two_captures_give_the_reviewed_digest",
    "tests/interchange/inventree/test_live_import.py::test_the_live_catalogue_imports_repeats_and_rebuilds",
    "tests/interchange/inventree/test_write_export_live.py::test_a_view_only_token_cannot_create",
    "tests/interchange/inventree/test_write_export_live.py::test_a_live_company_reads_back_and_a_second_apply_sends_nothing",
    "tests/interchange/inventree/test_write_export_live.py::test_a_live_apply_stopped_after_its_create_resumes_with_one_object",
)

# Only the disposable test stack. Mapping changes use scripted inputs until group acceptance.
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
