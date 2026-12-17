"""Acceptance of the seeded InvenTree test stack (make test-inventree starts and stops it).

The tests read the KN_TEST_INVENTREE_* variables that kn_with_inventree_test_stack exports and skip
without them.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from kn.interchange.inventree.client import Client, ClientError, Endpoint
from kn.interchange.inventree.release import load_release
from kn.interchange.inventree.seed import load_catalogue, verify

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
