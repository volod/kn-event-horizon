"""How this host reaches an instance: the owner's through the KN_INVENTREE_* variables, KN's own
stacks through their own CA and token, in one shell and without editing .env."""

from pathlib import Path

import pytest

from kn.interchange.inventree.access import INSTANCES, AccessError
from kn.interchange.inventree.instance import KN_STACKS, resolve_instance, stack_secrets
from kn.sources.config import load_crawler_config

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PEM = "-----BEGIN CERTIFICATE-----\n{}\n-----END CERTIFICATE-----\n"
DEV_URL = "https://inventree-dev.localhost:48443"
OWNER_URL = "https://inventree.localhost:18443"


@pytest.fixture
def owner_shell(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A shell whose variables describe the owner's instance with its own CA and token."""
    owner = tmp_path / "owner"
    owner.mkdir()
    (owner / "root-ca.crt").write_text(PEM.format("AAAA"))
    (owner / "token").write_text("inv-owner\n")
    monkeypatch.setenv("KN_INVENTREE_URL", OWNER_URL)
    monkeypatch.setenv("KN_INVENTREE_CA_FILE", str(owner / "root-ca.crt"))
    monkeypatch.setenv("KN_INVENTREE_TOKEN_FILE", str(owner / "token"))
    monkeypatch.setenv("KN_INVENTREE_CA_SHA256", "ab" * 32)
    return owner


def test_the_development_profile_is_a_read_only_candidate_like_the_owners() -> None:
    dev = load_crawler_config(PROJECT_ROOT / INSTANCES / "kn-inventree-dev.yaml")
    owner = load_crawler_config(PROJECT_ROOT / INSTANCES / "vl-itree.yaml")
    assert dev["approval"] == {"state": "candidate"}
    assert dev["exchange"] == {"direction": "import", "field_ownership": []}
    assert dev["identity"]["source_id"] == "microelectronics:kn-inventree-dev"
    assert dev["access"]["endpoints"] == [f"{DEV_URL}/api/"]
    assert dev["access"]["adapter"]["resources"] == owner["access"]["adapter"]["resources"]
    assert "ca_sha256" not in dev["access"]["adapter"]
    assert dev["parse"] == owner["parse"]


def test_a_kn_stack_uses_its_own_ca_and_token_beside_the_owners_variables(
    tmp_path: Path, owner_shell: Path
) -> None:
    data = tmp_path / "data"
    secrets = data / "inventree-dev" / "secrets"
    secrets.mkdir(parents=True)
    (secrets / "root-ca.crt").write_text(PEM.format("AAAB"))
    found = resolve_instance(PROJECT_ROOT, data, "kn-inventree-dev")

    assert (found.url, found.ca_file, found.token_file) == (
        DEV_URL,
        secrets / "root-ca.crt",
        secrets / "token",
    )
    assert found.source_id == "microelectronics:kn-inventree-dev"
    # The same shell still reaches the owner's instance through its variables.
    with pytest.raises(AccessError, match="KN_INVENTREE_CA_SHA256"):
        resolve_instance(PROJECT_ROOT, data, "vl-itree")


def test_the_owners_instance_follows_the_variables(
    tmp_path: Path, owner_shell: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("KN_INVENTREE_CA_SHA256")
    found = resolve_instance(PROJECT_ROOT, tmp_path / "data", "vl-itree")
    assert (found.url, found.ca_file, found.token_file) == (
        OWNER_URL,
        owner_shell / "root-ca.crt",
        owner_shell / "token",
    )


def test_a_kn_stack_without_its_ca_is_refused(tmp_path: Path, owner_shell: Path) -> None:
    with pytest.raises(AccessError, match=r"inventree-dev/secrets/root-ca\.crt"):
        resolve_instance(PROJECT_ROOT, tmp_path / "data", "kn-inventree-dev")


def test_only_kns_stacks_have_stack_secrets(tmp_path: Path) -> None:
    assert {stack_secrets(tmp_path, name) for name in KN_STACKS} == {
        tmp_path / "inventree-dev" / "secrets",
        tmp_path / "inventree-test" / "secrets",
        tmp_path / "inventree-candidate" / "secrets",
    }
    assert stack_secrets(tmp_path, "vl-itree") is None
    assert stack_secrets(tmp_path, "kn-inventree-owner") is None
