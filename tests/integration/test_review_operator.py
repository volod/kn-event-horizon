"""Normal CLI parsing, terminal authorization, SQL application, and stable list output."""

import json
import logging
from contextlib import contextmanager

import sqlalchemy as sa

from kn import cli
from kn.evidence.store import record
from kn.review import operator
from kn.review.journal import Journal
from kn.review.store import decision_table
from tests.evidence.fixtures import claim, fact
from tests.identity.test_identity_operator import Session
from tests.instants import OUTSIDE
from tests.integration.test_review_queue import prepare


class Engine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def begin(self):
        with self.connection.begin_nested():
            yield self.connection

    def dispose(self):
        pass


def test_cli_prepares_reviews_accepts_and_revokes_a_field(
    rebuild_connection, tmp_path, monkeypatch, caplog
):
    connection = rebuild_connection
    resolver, _ = prepare(connection, tmp_path)
    monkeypatch.setattr(operator, "engine_from_env", lambda role="reader": Engine(connection))
    monkeypatch.setattr(operator, "read_transaction", Engine.begin)
    dataset = resolver.dataset("kn.core.semantic", "namespace_labels")
    row = dict(
        connection.execute(
            sa.select(dataset.table).order_by(*dataset.table.primary_key.columns).limit(1)
        )
        .mappings()
        .one()
    )
    query = tmp_path / "query.json"
    query.write_text(
        json.dumps(
            {
                "contract_id": "kn.core.semantic",
                "dataset": "namespace_labels",
                "key": [part.model_dump(mode="json") for part in dataset.key(row)],
                "purpose": "terminology",
                "field_id": "semantic.namespace_labels.label",
            }
        )
    )
    with caplog.at_level(logging.INFO):
        assert cli.main(["review", "list", "--target", str(query), "--json"]) == 0
        result = json.loads(caplog.records[-1].message)
        assert result["state"] == "unreviewed"
        target = tmp_path / "target.json"
        target.write_text(json.dumps(result["target"]))
        common = [
            "review",
            "decide",
            "--target",
            str(target),
            "--performed-at",
            "2026-03-01T12:00:00Z",
            "--reason",
            "Compared label",
            "--evidence",
            "review:fixture",
            "--domain",
            "fixture",
            "--json",
        ]
        session = Session("yes")
        monkeypatch.setattr(operator, "TTY", session)
        for value in OUTSIDE:
            refused = ["--request-id", "refused", "--outcome", "accept", "--performed-at", value]
            assert cli.main([*common, *refused]) == 1
            assert json.loads(caplog.records[-1].message)["error"]["code"] == "E_INPUT"
        assert Journal(tmp_path, "fixture").read() == ()
        assert connection.scalar(sa.select(sa.func.count()).select_from(decision_table())) == 0
        assert cli.main([*common, "--request-id", "accept-label", "--outcome", "accept"]) == 0
        accepted = json.loads(caplog.records[-1].message)["decision"]
        assert accepted["target"]["scope"] == "field"
        assert accepted["reviewer"].startswith("local:")
        assert result["target"]["version"] in session.output.message
        monkeypatch.setattr(operator, "TTY", Session("yes"))
        assert (
            cli.main(
                [
                    *common,
                    "--request-id",
                    "revoke-label",
                    "--outcome",
                    "revoke",
                    "--predecessor",
                    accepted["decision_id"],
                ]
            )
            == 0
        )
        assert cli.main(["review", "list", "--target", str(query), "--json"]) == 0
        assert json.loads(caplog.records[-1].message)["human_verified_at"] is None
        assert len(Journal(tmp_path, "fixture").read()) == 2


def test_overrides_lists_flags_even_after_the_review_item_is_settled(rebuild_connection, tmp_path):
    connection = rebuild_connection
    resolver, _ = prepare(connection, tmp_path)
    value = claim()
    record(connection, [value, fact(value, owner_override=True)])
    result = operator.listing(connection, tmp_path, resolver, overrides=True)
    assert len(result["overrides"]) == 1
    assert result["overrides"][0]["owner_override"] is True


def test_ordinary_import_review_and_read(
    command_database, committed_database, committed_engine, source_package, tmp_path, monkeypatch
):
    from kn.contracts.registry import registered_contracts
    from kn.db.rebuild import rebuild
    from kn.review.targets import ContractResolver
    from tests.integration.review_fixtures import SATCOM, TERMINAL, first

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("KN_DATABASE_URL", str(command_database.set(database=committed_database)))
    monkeypatch.delenv("KN_POSTGRES_PASSWORD_FILE", raising=False)
    with committed_engine.begin() as connection:
        rebuild(connection, data_dir=tmp_path)
    logins = []

    def connected(connection):
        logins.append(connection.exec_driver_sql("SELECT session_user").scalar())
        connection.rollback()

    def run(login, *args):
        sa.event.listen(sa.Engine, "engine_connect", connected)
        try:
            assert cli.main(list(args)) == 0
            assert set(logins) == {login}
        finally:
            logins.clear()
            sa.event.remove(sa.Engine, "engine_connect", connected)

    run("kn_loader", "space", "satcom", "import", str(source_package))
    dataset = ContractResolver.registered(registered_contracts()).dataset(SATCOM, "terminal_models")
    with committed_engine.connect() as connection:
        row = first(connection, dataset, terminal_id=TERMINAL)
    target = tmp_path / "target.json"
    target.write_text(dataset.target(row, "factual").model_dump_json())
    monkeypatch.setattr(operator, "TTY", Session("yes"))
    run(
        "kn_loader",
        "review",
        "decide",
        "--target",
        str(target),
        "--request-id",
        "role-check",
        "--outcome",
        "accept",
        "--performed-at",
        "2026-03-01T12:00:00Z",
        "--reason",
        "Checked terminal",
        "--evidence",
        "review:fixture",
        "--domain",
        "fixture",
    )
    run("kn_reader", "review", "list")
    run("kn_reader", "source", "list")
    run("kn_reader", "db", "verify")


def test_review_excludes_deletion_of_a_replaceable_target(seeded_connection):
    from kn.contracts.registry import registered_contracts
    from kn.review.targets import ContractResolver
    from tests.evidence.fixtures import one_of_each
    from tests.integration.review_fixtures import first

    connection = seeded_connection
    connection.exec_driver_sql("SET LOCAL ROLE kn_loader")
    record(connection, one_of_each())
    resolver = ContractResolver.registered(registered_contracts())
    dataset = resolver.dataset("kn.core.evidence", "review_items")
    resolver.resolve(connection, dataset.target(first(connection, dataset), "factual"))
    assert connection.exec_driver_sql(
        "SELECT granted FROM pg_locks WHERE pid = pg_backend_pid() "
        "AND relation = 'evidence.review_items'::regclass AND mode = 'ShareLock'"
    ).scalar_one_or_none()
