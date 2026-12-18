"""InvenTree access helpers in scripts/shared/inventree*.sh, run against stubbed tools.

The development stack and KN's release clone are in test_inventree_dev_shell.py, and the named
test and candidate stacks are in test_inventree_stacks_shell.py.
"""

import json
import re
import subprocess
from pathlib import Path

from tests.scripts.inventree_shell_support import (
    TOKEN,
    VIEW_ROLES,
    calls,
    checkout,
    mode,
    pin,
    run,
)

HEX_PASSWORD = re.compile(r"^INVENTREE_DB_PASSWORD=[0-9a-f]{64}$", re.MULTILINE)
DEV_LINES = (
    "INVENTREE_BIND_ADDR=127.0.0.1",
    "INVENTREE_HTTP_PORT=48080",
    "INVENTREE_HTTPS_PORT=48443",
    "INVENTREE_SITE_URL=https://inventree-dev.localhost:48443",
    "INVENTREE_TLS_MODE=internal",
    "INVENTREE_DB_HOST_PORT=45433",
    "ITREE_INSTANCE=kn-inventree-dev",
)


def _stack(tmp_path: Path) -> Path:
    return tmp_path / "data" / "inventree-dev" / "vl-itree"


def _secrets(tmp_path: Path) -> Path:
    return tmp_path / "data" / "inventree-dev" / "secrets"


def _prepare(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """Prepare the development stack from a fake manifest repository."""
    remote = tmp_path / "remote" / "vl-itree"
    if not remote.exists():
        checkout(remote.parent)
    return run(tmp_path, "kn_inventree_stack_prepare DEV", **{**pin(remote), **env})


def _access(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    if not (_stack(tmp_path) / ".env").exists():
        assert _prepare(tmp_path).returncode == 0
    return run(tmp_path, "kn_inventree_stack_access DEV", **env)


def test_the_fakes_never_read_the_checkouts_env_file(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    root.mkdir()
    (root / ".env").write_text("DATA_DIR=.data\nKN_INVENTREE_URL=https://owner.example.com\n")
    result = run(
        tmp_path, 'printf "%s %s" "$DATA_DIR" "$(kn_inventree_url)"', PROJECT_ROOT=str(root)
    )
    assert result.stdout == f"{tmp_path / 'data'} https://inventree.localhost:18443"


def test_prepare_writes_a_private_loopback_configuration_and_validates_it(tmp_path: Path) -> None:
    # The variables of another instance, such as the owner's, do not change the stack.
    result = _prepare(tmp_path, KN_INVENTREE_URL="https://inventree.lan:8443")

    assert result.returncode == 0, result.stderr
    local = _stack(tmp_path) / ".env"
    text = local.read_text()
    assert mode(local) == 0o600
    assert HEX_PASSWORD.search(text)
    assert all(line in text.splitlines() for line in DEV_LINES)
    assert f"itree|{_stack(tmp_path)}|check" in calls(tmp_path)
    password = HEX_PASSWORD.search(text)
    assert password is not None and password.group(0) not in result.stdout + result.stderr


def test_prepare_keeps_a_matching_file_and_refuses_other_ports(tmp_path: Path) -> None:
    assert _prepare(tmp_path).returncode == 0
    local = _stack(tmp_path) / ".env"
    local.write_text("INVENTREE_DB_PASSWORD=" + "b" * 64 + "\n" + "\n".join(DEV_LINES) + "\n")
    kept = _prepare(tmp_path)
    assert kept.returncode == 0, kept.stderr
    assert "b" * 64 in local.read_text()

    other = _prepare(tmp_path, KN_INVENTREE_DEV_HTTPS_PORT="19443")
    assert other.returncode == 1
    assert "INVENTREE_HTTPS_PORT=19443" in other.stderr


def test_prepare_adds_a_missing_setting_to_an_earlier_file(tmp_path: Path) -> None:
    assert _prepare(tmp_path).returncode == 0
    local = _stack(tmp_path) / ".env"
    lines = [line for line in DEV_LINES if not line.startswith("INVENTREE_DB_HOST_PORT")]
    local.write_text("INVENTREE_DB_PASSWORD=" + "c" * 64 + "\n" + "\n".join(lines) + "\n")
    added = _prepare(tmp_path)
    assert added.returncode == 0, added.stderr
    assert local.read_text().splitlines()[-1] == "INVENTREE_DB_HOST_PORT=45433"


def test_access_stores_one_private_token_and_keeps_it_on_a_rerun(tmp_path: Path) -> None:
    first = _access(tmp_path)

    assert first.returncode == 0, first.stderr
    token = _secrets(tmp_path) / "token"
    assert token.read_text() == TOKEN + "\n"
    assert mode(token) == 0o600
    assert mode(token.parent) == 0o700
    assert (_secrets(tmp_path) / "root-ca.crt").read_text() == "CERT\n"
    assert TOKEN not in first.stdout + first.stderr
    assert "InvenTree 1.7.6 (API 570)" in first.stdout
    assert "Profile kn-inventree-dev allows" in first.stdout

    second = _access(tmp_path)
    assert second.returncode == 0, second.stderr
    issues = [line.split("|")[1] for line in calls(tmp_path) if line.startswith("docker|")]
    assert issues == ["issue=1", "issue=0"]
    assert token.read_text() == TOKEN + "\n"
    assert all(TOKEN not in line for line in calls(tmp_path))
    assert not (tmp_path / "data" / "secrets" / "inventree").exists()


def test_access_fails_when_the_server_does_not_confirm(tmp_path: Path) -> None:
    result = _access(tmp_path, KN_TEST_DOCKER_STATUS="1")

    assert result.returncode == 1
    assert "kn-exchange" in result.stderr
    assert not (_secrets(tmp_path) / "token").exists()


def _with_access(tmp_path: Path) -> dict[str, str]:
    secrets = tmp_path / "node"
    secrets.mkdir()
    (secrets / "ca.crt").write_text("CERT\n")
    (secrets / "token").write_text(TOKEN + "\n")
    return {
        "KN_INVENTREE_URL": "https://inventree.lan:8443",
        "KN_INVENTREE_CA_FILE": str(secrets / "ca.crt"),
        "KN_INVENTREE_TOKEN_FILE": str(secrets / "token"),
    }


def test_check_reads_a_separate_node_with_its_ca_and_keeps_the_token_off_the_command_line(
    tmp_path: Path,
) -> None:
    result = run(tmp_path, "kn_inventree_check", **_with_access(tmp_path))

    assert result.returncode == 0, result.stderr
    assert "https://inventree.lan:8443" in result.stdout
    curls = [line for line in calls(tmp_path) if line.startswith("curl|")]
    assert [line.rsplit(" ", 1)[1] for line in curls] == [
        "https://inventree.lan:8443/api/",
        "https://inventree.lan:8443/api/user/me/roles/",
    ]
    assert all("--cacert" in line and TOKEN not in line for line in curls)


def test_check_refuses_write_rights_staff_and_a_missing_role(tmp_path: Path) -> None:
    access = _with_access(tmp_path)
    for roles in (
        {"username": "kn-exchange", "roles": {**VIEW_ROLES, "part": ["view", "change"]}},
        {"username": "kn-exchange", "roles": VIEW_ROLES, "is_staff": True},
        {"username": "kn-exchange", "roles": {"part": ["view"], "part_category": ["view"]}},
    ):
        result = run(tmp_path, "kn_inventree_check", KN_TEST_ROLES=json.dumps(roles), **access)
        assert result.returncode != 0
        assert "view-only" in result.stderr


def test_check_refuses_roles_beyond_the_three(tmp_path: Path) -> None:
    roles = {"username": "kn-exchange", "roles": {**VIEW_ROLES, "sales_order": ["view"]}}
    result = run(
        tmp_path, "kn_inventree_check", KN_TEST_ROLES=json.dumps(roles), **_with_access(tmp_path)
    )
    assert result.returncode == 1
    assert "sales_order: view is not allowed" in result.stderr


def test_check_sends_no_token_when_the_profile_is_refused(tmp_path: Path) -> None:
    script = 'kn_inventree_fingerprint() { printf "%064d" 0; }\nkn_inventree_check absent-instance'
    result = run(tmp_path, script, **_with_access(tmp_path))
    assert result.returncode == 1
    assert "interchange/inventree/instances/absent-instance.yaml" in result.stderr
    assert not [line for line in calls(tmp_path) if line.startswith("curl|")]


def test_check_warns_on_another_release_and_refuses_plain_http_or_missing_files(
    tmp_path: Path,
) -> None:
    access = _with_access(tmp_path)
    other = run(
        tmp_path,
        "kn_inventree_check",
        KN_TEST_INFO=json.dumps({"apiVersion": 579, "version": "1.8.0"}),
        **access,
    )
    assert other.returncode == 0, other.stderr
    assert "WARNING: the target release is 1.7.6" in other.stdout
    plain = run(tmp_path, "kn_inventree_check", **{**access, "KN_INVENTREE_URL": "http://x:80"})
    assert plain.returncode == 1 and "https://" in plain.stderr
    missing = run(
        tmp_path,
        "kn_inventree_check",
        **{**access, "KN_INVENTREE_TOKEN_FILE": str(tmp_path / "absent")},
    )
    assert missing.returncode == 1 and "KN_INVENTREE_TOKEN_FILE" in missing.stderr
    fingerprint = run(tmp_path, "kn_inventree_check", KN_INVENTREE_CA_SHA256="AB:CD", **access)
    assert fingerprint.returncode == 1


def test_access_replaces_a_token_that_the_instance_refuses(tmp_path: Path) -> None:
    token = _secrets(tmp_path) / "token"
    token.parent.mkdir(parents=True)
    token.write_text("inv-of-an-earlier-volume\n")
    result = _access(tmp_path, KN_TEST_ME_CODE="401")

    assert result.returncode == 0, result.stderr
    assert "not valid for this instance" in result.stdout
    assert token.read_text() == TOKEN + "\n"
    docker = [line for line in calls(tmp_path) if line.startswith("docker|")]
    assert [line.split("|")[1:3] for line in docker] == [["issue=1", "rights=view"]]
    assert "-e KN_USER -e KN_STAFF -e KN_ISSUE kn-inventree-dev-server" in docker[0]
