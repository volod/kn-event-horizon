"""The harness refuses a database that holds another application's tables, such as InvenTree's."""

import pytest

from tests.integration.harness import FOREIGN_SCHEMA, HarnessError, IntegrationDatabase

FOREIGN_TABLE = "kn_test_foreign_django_migrations"


def test_the_kn_database_passes_and_extension_tables_do_not_count(
    integration_database: IntegrationDatabase,
) -> None:
    integration_database.check()


def test_a_table_of_another_application_stops_the_run(
    integration_database: IntegrationDatabase,
) -> None:
    table = f"{FOREIGN_SCHEMA}.{FOREIGN_TABLE}"
    with integration_database.connect(autocommit=True) as connection:
        connection.execute(f"CREATE TABLE {table} (id integer)")
        try:
            with pytest.raises(
                HarnessError, match=f"holds tables of another application.*{FOREIGN_TABLE}"
            ):
                integration_database.check()
        finally:
            connection.execute(f"DROP TABLE {table}")
