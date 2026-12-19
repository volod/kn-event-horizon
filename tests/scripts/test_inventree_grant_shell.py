"""Local write-role grants for a write-approved InvenTree instance."""

import json
from pathlib import Path

from tests.scripts.inventree_shell_support import TOKEN, calls, mode, run

WRITE_ROLES = {
    "username": "kn-exchange",
    "is_staff": True,
    "roles": {
        "part": ["view", "add", "change"],
        "part_category": ["view"],
        "purchase_order": ["view", "add", "change"],
    },
}
PROXY = "inventree-proxy\t127.0.0.1:18443->18443/tcp, 127.0.0.1:18080->18080/tcp"


def _owner(tmp_path: Path) -> dict[str, str]:
    secrets = tmp_path / "data" / "secrets" / "inventree"
    secrets.mkdir(parents=True)
    (secrets / "root-ca.crt").write_text("CERT\n")
    (secrets / "token").write_text("inv-old\n")
    return {
        "PROJECT_ROOT": str(Path(__file__).resolve().parents[2]),
        "KN_INVENTREE_URL": "https://inventree.localhost:18443",
        "KN_INVENTREE_CA_FILE": str(secrets / "root-ca.crt"),
        "KN_INVENTREE_TOKEN_FILE": str(secrets / "token"),
        "KN_TEST_PS_PORTS": PROXY,
        "KN_TEST_ROLES": json.dumps(WRITE_ROLES),
    }


def test_write_access_grants_the_approved_roles_and_stores_a_token(tmp_path: Path) -> None:
    env = _owner(tmp_path)
    result = run(
        tmp_path,
        'kn_inventree_fingerprint() { printf "%064d\\n" 0; }\nkn_inventree_write_access vl-itree',
        **env,
    )
    token = Path(env["KN_INVENTREE_TOKEN_FILE"])

    assert result.returncode == 0, result.stderr
    assert token.read_text() == TOKEN + "\n"
    assert mode(token) == 0o600
    docker = [line for line in calls(tmp_path) if line.startswith("docker|")]
    assert any(
        "inventree-server" in line and "write=part purchase_order" in line for line in docker
    )
    assert TOKEN not in result.stdout + result.stderr


def test_write_access_refuses_a_kn_stack_and_a_remote_url(tmp_path: Path) -> None:
    env = _owner(tmp_path)
    stack = run(tmp_path, "kn_inventree_write_access kn-inventree-dev", **env)
    remote = run(
        tmp_path,
        'kn_inventree_fingerprint() { printf "%064d\\n" 0; }\nkn_inventree_write_access vl-itree',
        **{**env, "KN_INVENTREE_URL": "https://inventree.example.com:8443"},
    )

    assert stack.returncode == 1 and "view-only" in stack.stderr
    assert remote.returncode == 1
    assert not [line for line in calls(tmp_path) if "manage.py" in line]
