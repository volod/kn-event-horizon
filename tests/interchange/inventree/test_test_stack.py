"""Acceptance of the seeded InvenTree test stack (make test-inventree starts and stops it).

The tests read the KN_TEST_INVENTREE_* variables that kn_with_inventree_test_stack exports and skip
without them.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from kn.archive import Archive
from kn.interchange.inventree.capture import capture
from kn.interchange.inventree.client import Client, ClientError, Endpoint
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.profile_checks import ORDERING
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.release import load_release
from kn.interchange.inventree.seed import load_catalogue, verify
from kn.interchange.inventree.snapshots import compare, load_stored, mapped

pytestmark = pytest.mark.inventree

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEST_INSTANCE = "kn-inventree-test"
LOOPBACK_ADDRESSES = {"127.0.0.1", "::1"}
VARIABLES = ("URL", "CA_FILE", "TOKEN_FILE", "SEED_TOKEN_FILE", "CATALOGUE")


@pytest.fixture(scope="module")
def stack() -> dict[str, str]:
    values = {name: os.environ.get(f"KN_TEST_INVENTREE_{name}", "") for name in VARIABLES}
    if not all(values.values()):
        pytest.skip("no InvenTree test stack; run make test-inventree")
    return values


def _endpoint(stack: dict[str, str], token: str) -> Endpoint:
    return Endpoint(stack["URL"], Path(stack["CA_FILE"]), Path(stack[token]))


def test_the_stack_reports_the_pinned_target_release(stack: dict[str, str]) -> None:
    release = load_release(PROJECT_ROOT)
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        info = client.info()
    assert (info["version"], info["apiVersion"]) == (release.version, release.api_version)


def test_the_api_holds_the_seed_catalogue(stack: dict[str, str]) -> None:
    catalogue = load_catalogue(Path(stack["CATALOGUE"]))
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        counts = verify(client, catalogue)
    assert counts == {section: len(items) for section, items in catalogue.items()}
    assert all(counts.values())


def test_the_kn_token_cannot_write(stack: dict[str, str]) -> None:
    with Client(_endpoint(stack, "TOKEN_FILE")) as client, pytest.raises(ClientError, match="403"):
        client.create("/api/company/", {"name": "KN view-only probe", "currency": "USD"})


def test_no_port_is_published_beyond_loopback(stack: dict[str, str]) -> None:
    names = subprocess.run(
        [
            "docker",
            "ps",
            "--quiet",
            "--filter",
            f"label=com.docker.compose.project={TEST_INSTANCE}",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert names
    inspected = subprocess.run(
        ["docker", "inspect", *names], check=True, capture_output=True, text=True
    ).stdout
    bindings = [
        binding
        for container in json.loads(inspected)
        for port in (container["NetworkSettings"]["Ports"] or {}).values()
        for binding in port or []
    ]
    assert bindings
    assert {binding["HostIp"] for binding in bindings} <= LOOPBACK_ADDRESSES


def _instance(stack: dict[str, str]) -> Instance:
    """The test stack. It has no profile: a profile needs a host name with a dot."""
    return Instance(
        instance_id=TEST_INSTANCE,
        source_id=f"microelectronics:{TEST_INSTANCE}",
        url=stack["URL"],
        ca_file=Path(stack["CA_FILE"]),
        token_file=Path(stack["TOKEN_FILE"]),
        timeout_seconds=30,
        max_response_bytes=10_485_760,
        retention_days=1,
        config_sha256="0" * 64,
    )


def test_two_captures_give_the_reviewed_digest(stack: dict[str, str], tmp_path: Path) -> None:
    target = str(load_release(PROJECT_ROOT).api_version)
    reviewed = load_stored(PROJECT_ROOT, target)
    assert reviewed is not None
    archive = Archive(tmp_path / "archive")
    runs = [
        capture(tmp_path, tmp_path / "data", archive, _instance(stack), target) for _ in range(2)
    ]
    assert [run.status for run in runs] == ["captured", "unchanged"]
    assert {run.snapshot.digest for run in runs} == {reviewed.digest}
    assert archive.verify()["captures"] == 4
    comparison = compare(PROJECT_ROOT, runs[0].snapshot, target)
    assert comparison is not None
    assert (comparison.status, comparison.profile is not None) == ("matched", True)


def test_the_server_runs_the_pinned_image(stack: dict[str, str]) -> None:
    tag, digest = load_release(PROJECT_ROOT).pins["INVENTREE"]
    image = subprocess.run(
        ["docker", "inspect", "--format", "{{.Config.Image}}", f"{TEST_INSTANCE}-server"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert image == f"inventree/inventree:{tag}@{digest}"


@pytest.mark.parametrize(
    ("model", "path"),
    [
        ("company", "/api/company/"),
        ("manufacturerpart", "/api/company/part/manufacturer/"),
        ("supplierpart", "/api/company/part/"),
        ("parametertemplate", "/api/parameter/template/"),
        ("parameter", "/api/parameter/"),
        ("partcategory", "/api/part/category/"),
        ("part", "/api/part/"),
        ("attachment", "/api/attachment/"),
    ],
)
def test_the_view_roles_read_the_metadata_of_a_bindable_model(
    stack: dict[str, str], model: str, path: str
) -> None:
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        # The seed comes first. Live write tests add objects later, some with a KN binding.
        key = min(item["pk"] for item in client.items(path))
        assert client.get(f"/api/metadata/{model}/{key}/") == {"metadata": {}}


def test_a_price_break_has_no_metadata(stack: dict[str, str]) -> None:
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        key = next(client.items("/api/company/price-break/"))["pk"]
        with pytest.raises(ClientError, match="HTTP 500"):
            client.get(f"/api/metadata/supplierpricebreak/{key}/")


def test_a_supplier_part_list_returns_fields_its_schema_omits(stack: dict[str, str]) -> None:
    """The adapter reads availability from fields that a schema diff cannot see."""
    reviewed = load_stored(PROJECT_ROOT, str(load_release(PROJECT_ROOT).api_version))
    assert reviewed is not None
    resource = next(item for item in reviewed.resources if item.resource == "supplier_part")
    listed = next(item for item in resource.operations if item.operation == "list")
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        live = next(client.items("/api/company/part/")).keys()
    declared = {field.name for field in listed.fields}
    assert live - declared == {"available", "availability_updated", "on_order"}


def _profile() -> InventreeProfile:
    reviewed = load_stored(PROJECT_ROOT, str(load_release(PROJECT_ROOT).api_version))
    assert reviewed is not None
    return mapped(PROJECT_ROOT, reviewed)


def test_a_list_returns_every_field_that_the_profile_reads(stack: dict[str, str]) -> None:
    """Also the fields that the schema does not declare."""
    profile, empty = _profile(), set()
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        for resource in profile.resources:
            listed = profile.operation(resource.resource, "list")
            assert listed is not None
            item = next(client.items(resource.endpoint, **resource.query), None)
            if item is None:
                empty.add(resource.resource)
                continue
            read = {
                *listed.fields,
                *(field.native for field in resource.mappings),
                *resource.semantic,
            }
            assert read <= item.keys(), resource.resource
    assert empty == set()


def test_the_server_sorts_by_each_update_cursor(stack: dict[str, str]) -> None:
    cursors = {item.endpoint: item.cursor.field for item in _profile().resources}
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        for endpoint, field in cursors.items():
            if field is None:
                continue
            newest, oldest = (
                [item[field] for item in client.items(endpoint, **{ORDERING: order})]
                for order in (f"-{field}", field)
            )
            assert len(newest) > 1 and None not in newest
            assert newest == sorted(newest, reverse=True)
            assert oldest == sorted(oldest)
