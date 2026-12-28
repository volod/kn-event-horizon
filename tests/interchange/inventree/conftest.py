"""The scripted InvenTree instance, and the state in which the live tests find the test stack."""

import os
from pathlib import Path

import pytest

from kn.interchange.inventree.client import Client, Endpoint
from tests.interchange.inventree.import_support import (  # noqa: F401
    instance_profile,
    instance_site,
)

# The names of the companies that the live write tests create. The seed has none.
LEFTOVER = "KN export "
VARIABLES = tuple(f"KN_TEST_INVENTREE_{name}" for name in ("URL", "CA_FILE", "SEED_TOKEN_FILE"))


@pytest.fixture(scope="session", autouse=True)
def _leftovers_have_no_role() -> None:
    """Take earlier test companies out of the import, because the stack keeps its data.

    A company with a role and the metadata of KN is a copy that an import reports as a conflict.
    """
    url, ca_file, token_file = (os.environ.get(name, "") for name in VARIABLES)
    if not (url and ca_file and token_file):
        return
    base = url.rstrip("/").removesuffix("/api")
    with Client(Endpoint(base, Path(ca_file), Path(token_file))) as client:
        for row in list(client.items("/api/company/")):
            if row["name"].startswith(LEFTOVER) and (row["is_manufacturer"] or row["is_supplier"]):
                roles = {"is_manufacturer": False, "is_supplier": False}
                client.update(f"/api/company/{row['pk']}/", roles)
