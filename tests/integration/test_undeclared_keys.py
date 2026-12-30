"""The scan of stored values finds each form of a key or digest in a column without a role."""

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract, Field, Table
from tests.integration.undeclared_keys import undeclared_keys
from tests.interchange.ledger_fixture import kn
from tests.sample_keys import archive_id, sample_key

FOUND = {
    "digest": "ab" * 32,
    "named_digest": f"sha256:{'ab' * 32}",
    "object": kn("a1"),
    "record": archive_id("scan"),
    "claim": sample_key("claim", "scan"),
}
LEFT = {"words": "a claim about 12 kg", "number": "12", "short_digest": "ab" * 16}


def test_each_stored_form_is_found_unless_the_column_declares_it(
    rebuild_connection: Connection,
) -> None:
    values = {**FOUND, **LEFT, "declared": FOUND["digest"]}
    columns = (sa.Column(name, sa.Text) for name in values)
    table = sa.Table("scan", sa.MetaData(), *columns, prefixes=["TEMPORARY"])
    table.create(rebuild_connection)
    rebuild_connection.execute(table.insert().values(**values))
    roles = {"declared": '{"key": {"role": "native_id"}}'}
    fields = tuple(
        Field(name, f"scan.{name}", "string", False, False, extensions_json=roles.get(name, "{}"))
        for name in values
    )
    contract = Contract("scan", "1", "", "pg_temp", "", (Table("scan", fields, False),))
    assert undeclared_keys(rebuild_connection, (contract,)) == {f"pg_temp.scan.{n}" for n in FOUND}
