"""vl-itree 2.1+ in the access helpers: commands in the server run as the data owner, and access
verifies the API and the web UI before it creates the account. An earlier release keeps both off.
"""

import os
import subprocess
from pathlib import Path

from tests.scripts.inventree_shell_support import (
    DEFAULTS,
    GIT,
    RELEASE_TAG,
    TOKEN,
    calls,
    checkout,
    commit,
    pin,
    run,
)

OLD_DEFAULTS = "ITREE_DATA_DIR=.data\nITREE_INSTANCE=\nINVENTREE_HTTPS_PORT=8443\n"


def _dev(tmp_path: Path, defaults: str = DEFAULTS, verify: bool = True) -> Path:
    """The prepared development stack of a release with DEFAULTS, and an empty call log."""
    repo = checkout(tmp_path / "remote", defaults=defaults)
    if not verify:
        (repo / "scripts" / "lib" / "verify.sh").unlink()
        commit(repo, "a release before verify")
        subprocess.run([*GIT, "-C", str(repo), "tag", "-f", RELEASE_TAG], capture_output=True)
    prepared = run(tmp_path, "kn_inventree_stack_prepare DEV", **pin(repo))
    assert prepared.returncode == 0, prepared.stderr
    (tmp_path / "calls.log").write_text("")
    return tmp_path / "data" / "inventree-dev" / "vl-itree"


ACCESS = "kn_inventree_stack_access DEV"


def _launched(tmp_path: Path) -> list[str]:
    return [
        line.split("|", 2)[2] if line.startswith("itree|") else line.split("|", 1)[0]
        for line in calls(tmp_path)
        if line.startswith(("itree|", "docker|"))
    ]


def _exec(tmp_path: Path) -> str:
    docker = [line for line in calls(tmp_path) if line.startswith("docker|")]
    assert len(docker) == 1
    return docker[0]


def test_access_verifies_with_the_exported_ca_then_runs_as_the_user(tmp_path: Path) -> None:
    _dev(tmp_path)
    result = run(tmp_path, ACCESS)

    assert result.returncode == 0, result.stderr
    ca_file = tmp_path / "data" / "inventree-dev" / "secrets" / "root-ca.crt"
    assert _launched(tmp_path) == [f"export-ca {ca_file}", f"verify {ca_file}", "docker"]
    assert f"exec --user {os.getuid()}:{os.getgid()} -e KN_GROUP" in _exec(tmp_path)


def test_the_owner_follows_itree_uid_and_gid_of_the_stack(tmp_path: Path) -> None:
    stack = _dev(tmp_path)
    with (stack / ".env").open("a") as env:
        env.write("ITREE_UID=1234\nITREE_GID=5678\n")
    result = run(tmp_path, ACCESS)

    assert result.returncode == 0, result.stderr
    assert "exec --user 1234:5678 -e KN_GROUP" in _exec(tmp_path)


def test_a_failed_verify_stops_before_the_account(tmp_path: Path) -> None:
    _dev(tmp_path)
    result = run(tmp_path, ACCESS, KN_TEST_VERIFY_STATUS="1")

    assert result.returncode == 1
    assert "failed vl-itree's verify" in result.stderr
    assert not [line for line in calls(tmp_path) if line.startswith(("docker|", "curl|"))]
    assert not (tmp_path / "data" / "inventree-dev" / "secrets" / "token").exists()


def test_a_release_before_2_1_runs_as_root_and_skips_verify(tmp_path: Path) -> None:
    _dev(tmp_path, defaults=OLD_DEFAULTS, verify=False)
    result = run(tmp_path, ACCESS)

    assert result.returncode == 0, result.stderr
    assert not [line for line in _launched(tmp_path) if line.startswith("verify")]
    assert "--user" not in _exec(tmp_path)
    assert "exec -e KN_GROUP" in _exec(tmp_path)


def test_the_seed_writer_is_created_as_the_stack_owner(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    prepared = run(tmp_path, "kn_inventree_stack_prepare TEST", **pin(repo))
    assert prepared.returncode == 0, prepared.stderr
    stack = tmp_path / "data" / "inventree-test" / "vl-itree"
    with (stack / ".env").open("a") as env:
        env.write("ITREE_UID=4321\nITREE_GID=8765\n")
    python = tmp_path / "python"
    python.write_text("#!/bin/sh\nexit 0\n")
    python.chmod(0o755)
    script = f'kn_inventree_python() {{ echo "{python}"; }}\nkn_inventree_seed TEST --verify-only'
    seeded = run(tmp_path, script)

    assert seeded.returncode == 0, seeded.stderr
    writer = [line for line in calls(tmp_path) if line.startswith("docker|") and "exec" in line]
    assert len(writer) == 1
    assert "exec --user 4321:8765 -e KN_GROUP" in writer[0]
    assert "|rights=view add change|" in writer[0]
    assert all(TOKEN not in line for line in calls(tmp_path))
