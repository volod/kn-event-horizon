"""Live writes against the seeded InvenTree test stack. `make test-inventree` starts it."""

import os
from pathlib import Path
from uuid import uuid4

import pytest

from kn.interchange.inventree.client import Client, Endpoint
from kn.interchange.inventree.export.apply import apply_plan
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.http import HttpWriter
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.session import Connection
from tests.interchange.inventree.test_write_export import (
    AT,
    INSTANCE,
    ORIGIN,
    _adapter,
    _company_plan,
    _session,
)

pytestmark = pytest.mark.inventree
_URL = "KN_TEST_INVENTREE_URL"
_CA = "KN_TEST_INVENTREE_CA_FILE"
_VIEW = "KN_TEST_INVENTREE_TOKEN_FILE"
_SEED = "KN_TEST_INVENTREE_SEED_TOKEN_FILE"


def test_a_view_only_token_cannot_create(tmp_path: Path) -> None:
    plan = _company_plan(f"KN export view {uuid4().hex[:12]}")
    with pytest.raises(ExportError) as caught:
        _apply_live(tmp_path, plan, _VIEW)
    assert caught.value.reason == "permission_denied"


def test_a_live_company_reads_back_and_a_second_apply_sends_nothing(tmp_path: Path) -> None:
    name = f"KN export {uuid4().hex[:12]}"
    plan = _company_plan(name)
    first = _apply_live(tmp_path, plan, _SEED)
    assert first.receipts[0].outcome == "read_back_equal"
    second = _apply_live(tmp_path, plan, _SEED)
    assert second.receipts == ()
    assert second.skipped == 1
    # Without a KN role the company states none, so the import treats it as a customer.
    (row,) = _companies(name)
    assert (row["is_manufacturer"], row["is_supplier"]) == (False, False)


def test_a_live_apply_stopped_after_its_create_resumes_with_one_object(tmp_path: Path) -> None:
    name = f"KN export {uuid4().hex[:12]}"
    plan = _company_plan(name)
    with pytest.raises(RuntimeError, match="stopped"):
        _apply_live(tmp_path, plan, _SEED, Stopping)
    resumed = _apply_live(tmp_path, plan, _SEED)
    assert {item.outcome for item in resumed.receipts} == {"read_back_equal"}
    (row,) = _companies(name)
    assert {item.counterpart_key for item in resumed.receipts} == {str(row["pk"])}


class Stopping(HttpWriter):
    """Stops the apply between the create and the binding, as a killed process would."""

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        raise RuntimeError("stopped")


def _companies(name: str) -> list[dict[str, object]]:
    seed = _instance(_SEED)
    with Client(Endpoint(seed.url, seed.ca_file or Path(), seed.token_file)) as client:
        return list(client.items("/api/company/", name=name))


def _apply_live(data_dir: Path, plan, token_name: str, writer: type[HttpWriter] = HttpWriter):
    instance = _instance(token_name)
    with Connection(instance) as connection:
        return apply_plan(
            plan,
            session=_session(data_dir),
            writer=writer(connection, _adapter()),
            adapter=_adapter(),
            owners=_adapter().field_owners(INSTANCE, "owner_private"),
            at=AT,
            origin=ORIGIN,
            record_reviews=lambda items: None,
        )


def _instance(token_name: str) -> Instance:
    url = os.environ.get(_URL, "")
    ca_file = os.environ.get(_CA, "")
    token_file = os.environ.get(token_name, "")
    if not (url and ca_file and token_file):
        pytest.skip("no InvenTree test stack; run make test-inventree")
    if url.rstrip("/").endswith("/api"):
        url = url.rstrip("/")[:-4]
    return Instance(
        INSTANCE,
        "microelectronics:fixture",
        url.rstrip("/"),
        Path(ca_file),
        Path(token_file),
        30,
        2_000_000,
        1,
        "0" * 64,
    )
