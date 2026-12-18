"""InvenTree access helpers in scripts/shared/inventree*.sh, run against stubbed tools.

The vl-itree checkout of a host is in test_inventree_dev_shell.py, and the named test and candidate
stacks are in test_inventree_stacks_shell.py.
"""

import json
import re
import subprocess
from pathlib import Path

from tests.scripts.inventree_shell_support import (
    RELEASE_TAG,
    TOKEN,
    VIEW_ROLES,
    calls,
    checkout,
    head,
    mode,
    run,
)

HEX_PASSWORD = re.compile(r"^INVENTREE_DB_PASSWORD=[0-9a-f]{64}$", re.MULTILINE)
DEV_LINES = (
    "INVENTREE_BIND_ADDR=127.0.0.1",
    "INVENTREE_HTTP_PORT=18080",
    "INVENTREE_HTTPS_PORT=18443",
    "INVENTREE_SITE_URL=https://inventree.localhost:18443",
    "INVENTREE_TLS_MODE=internal",
    "INVENTREE_DB_HOST_PORT=15433",
)


def _prepare(tmp_path: Path, repo: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """Prepare the fake checkout, whose release tag is the pinned release."""
    pin = {"KN_TEST_PIN_COMMIT": head(repo, RELEASE_TAG)}
    return run(tmp_path, f'kn_inventree_dev_prepare "{repo}"', **{**pin, **env})


def test_the_fakes_never_read_the_checkouts_env_file(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    root.mkdir()
    (root / ".env").write_text("DATA_DIR=.data\nKN_INVENTREE_URL=https://owner.example.com\n")
    result = run(
        tmp_path, 'printf "%s %s" "$DATA_DIR" "$(kn_inventree_url)"', PROJECT_ROOT=str(root)
    )
    assert result.stdout == f"{tmp_path / 'data'} https://inventree.localhost:18443"


def test_prepare_writes_a_private_loopback_configuration_and_validates_it(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    result = _prepare(tmp_path, repo)

    assert result.returncode == 0, result.stderr
    local = repo / ".env"
    text = local.read_text()
    assert mode(local) == 0o600
    assert HEX_PASSWORD.search(text)
    assert all(line in text.splitlines() for line in DEV_LINES)
    assert f"itree|{repo}|check" in calls(tmp_path)
    assert "ITREE_INSTANCE" not in text
    password = HEX_PASSWORD.search(text)
    assert password is not None and password.group(0) not in result.stdout + result.stderr


def test_prepare_keeps_a_matching_file_and_refuses_other_ports(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    local = repo / ".env"
    local.write_text("INVENTREE_DB_PASSWORD=" + "b" * 64 + "\n" + "\n".join(DEV_LINES) + "\n")
    kept = _prepare(tmp_path, repo)
    assert kept.returncode == 0, kept.stderr
    assert "b" * 64 in local.read_text()

    other = _prepare(tmp_path, repo, KN_INVENTREE_DEV_HTTPS_PORT="19443")
    assert other.returncode == 1
    assert "INVENTREE_HTTPS_PORT=19443" in other.stderr


def test_prepare_adds_a_missing_setting_to_an_earlier_file(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    local = repo / ".env"
    local.write_text("INVENTREE_DB_PASSWORD=" + "c" * 64 + "\n" + "\n".join(DEV_LINES[:-1]) + "\n")
    added = _prepare(tmp_path, repo)
    assert added.returncode == 0, added.stderr
    assert local.read_text().splitlines()[-1] == "INVENTREE_DB_HOST_PORT=15433"


def test_prepare_refuses_a_relative_path_another_directory_and_a_remote_url(
    tmp_path: Path,
) -> None:
    repo = checkout(tmp_path)
    for script, message in (
        ("kn_inventree_dev_prepare vl-itree", "absolute path"),
        (f'kn_inventree_dev_prepare "{tmp_path}"', "not a vl-itree checkout"),
        ('kn_inventree_dev_prepare ""', "KN_VL_ITREE_DIR"),
    ):
        result = run(tmp_path, script)
        assert result.returncode == 1
        assert message in result.stderr
    remote = _prepare(tmp_path, repo, KN_INVENTREE_URL="https://inventree.lan:8443")
    assert remote.returncode == 1
    assert "another node" in remote.stderr
    assert not (repo / ".env").exists()


def test_access_stores_one_private_token_and_keeps_it_on_a_rerun(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    first = run(tmp_path, f'kn_inventree_dev_access "{repo}"')

    assert first.returncode == 0, first.stderr
    token = tmp_path / "data" / "secrets" / "inventree" / "token"
    assert token.read_text() == TOKEN + "\n"
    assert mode(token) == 0o600
    assert mode(token.parent) == 0o700
    assert (tmp_path / "data" / "secrets" / "inventree" / "root-ca.crt").read_text() == "CERT\n"
    assert TOKEN not in first.stdout + first.stderr
    assert "InvenTree 1.7.6 (API 570)" in first.stdout

    second = run(tmp_path, f'kn_inventree_dev_access "{repo}"')
    assert second.returncode == 0, second.stderr
    issues = [line.split("|")[1] for line in calls(tmp_path) if line.startswith("docker|")]
    assert issues == ["issue=1", "issue=0"]
    assert token.read_text() == TOKEN + "\n"
    assert all(TOKEN not in line for line in calls(tmp_path))


def test_access_fails_when_the_server_does_not_confirm(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    result = run(tmp_path, f'kn_inventree_dev_access "{repo}"', KN_TEST_DOCKER_STATUS="1")

    assert result.returncode == 1
    assert "kn-exchange" in result.stderr
    assert not (tmp_path / "data" / "secrets" / "inventree" / "token").exists()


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
    repo = checkout(tmp_path)
    token = tmp_path / "data" / "secrets" / "inventree" / "token"
    token.parent.mkdir(parents=True)
    token.write_text("inv-of-an-earlier-volume\n")
    result = run(tmp_path, f'kn_inventree_dev_access "{repo}"', KN_TEST_ME_CODE="401")

    assert result.returncode == 0, result.stderr
    assert "not valid for this instance" in result.stdout
    assert token.read_text() == TOKEN + "\n"
    docker = [line for line in calls(tmp_path) if line.startswith("docker|")]
    assert [line.split("|")[1:3] for line in docker] == [["issue=1", "rights=view"]]
    assert "-e KN_USER -e KN_STAFF -e KN_ISSUE inventree-server" in docker[0]
