"""The development stack kn-inventree-dev and KN's release clone, without any vl-itree checkout."""

import os
import subprocess
from pathlib import Path

import pytest

from tests.scripts.inventree_shell_support import (
    GIT,
    RELEASE_TAG,
    calls,
    checkout,
    commit,
    git_state,
    head,
    mode,
    pin,
    run,
)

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


def _clone(tmp_path: Path) -> Path:
    return tmp_path / "data" / "inventree-release" / "vl-itree.git"


def _prepare(tmp_path: Path, remote: Path, **env: str) -> subprocess.CompletedProcess[str]:
    return run(tmp_path, "kn_inventree_stack_prepare DEV", **{**pin(remote), **env})


def test_the_development_stack_runs_the_pinned_release_from_kns_clone(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    result = _prepare(tmp_path, remote)

    assert result.returncode == 0, result.stderr
    stack = _stack(tmp_path)
    env = stack / ".env"
    assert mode(env) == 0o600
    assert all(line in env.read_text().splitlines() for line in DEV_LINES)
    assert (stack / ".kn-release").read_text() == (
        f"release={RELEASE_TAG}\ncommit={head(remote, RELEASE_TAG)}\n"
    )
    assert head(_clone(tmp_path), f"refs/tags/{RELEASE_TAG}") == head(remote, RELEASE_TAG)
    assert f"itree|{stack}|check" in calls(tmp_path)
    assert not (remote / ".env").exists()
    run(tmp_path, "kn_inventree_stack_run DEV up && kn_inventree_stack_run DEV down")
    assert calls(tmp_path)[-2:] == [f"itree|{stack}|up", f"itree|{stack}|down"]


def test_the_clone_serves_later_runs_without_the_network(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    pins = pin(remote)
    assert _prepare(tmp_path, remote).returncode == 0
    remote.rename(tmp_path / "gone")
    result = run(tmp_path, "kn_inventree_stack_prepare TEST", **pins)

    assert result.returncode == 0, result.stderr
    assert "Fetching" not in result.stderr
    assert (tmp_path / "data" / "inventree-test" / "vl-itree" / ".kn-release").is_file()


def test_a_republished_tag_is_fetched_and_another_commit_than_the_pin_is_refused(
    tmp_path: Path,
) -> None:
    remote = checkout(tmp_path / "remote")
    assert _prepare(tmp_path, remote).returncode == 0
    (remote / "docs" / "README.md").write_text("republished\n")
    moved = commit(remote, "republished")
    subprocess.run([*GIT, "-C", str(remote), "tag", "-f", RELEASE_TAG], check=True)
    followed = _prepare(tmp_path, remote)
    assert followed.returncode == 0, followed.stderr
    assert "Fetching" in followed.stderr
    assert (_stack(tmp_path) / ".kn-release").read_text().endswith(f"commit={moved}\n")

    other = _prepare(tmp_path, remote, KN_TEST_PIN_COMMIT="0" * 40)
    assert other.returncode == 1
    assert f"{RELEASE_TAG} is {moved}" in other.stderr and "pins 0000" in other.stderr
    missing = _prepare(tmp_path, remote, KN_TEST_PIN_TAG="v0.0.1")
    assert missing.returncode == 1 and "no release tag v0.0.1" in missing.stderr


def test_a_first_run_without_the_repository_prepares_nothing(tmp_path: Path) -> None:
    env = {"KN_TEST_PIN_COMMIT": "0" * 40, "KN_TEST_PIN_REPOSITORY": str(tmp_path / "absent")}
    result = run(tmp_path, "kn_inventree_stack_prepare DEV", **env)

    assert result.returncode == 1 and "could not fetch" in result.stderr
    assert not (_stack(tmp_path) / ".env").exists()
    assert not [line for line in calls(tmp_path) if line.startswith("itree|")]


def test_a_candidate_comes_from_the_remote_or_read_only_from_a_local_checkout(
    tmp_path: Path,
) -> None:
    remote = checkout(tmp_path / "remote")
    subprocess.run([*GIT, "-C", str(remote), "switch", "-q", "-c", "next"], check=True)
    (remote / "docker" / "versions.env").write_text("INVENTREE_TAG=1.8.0\n")
    branch = commit(remote, "candidate")
    stack = tmp_path / "data" / "inventree-candidate" / "vl-itree"
    fetched = run(tmp_path, "kn_inventree_stack_prepare CANDIDATE next", **pin(remote))
    assert fetched.returncode == 0, fetched.stderr
    assert (stack / ".kn-release").read_text() == f"release=next\ncommit={branch}\n"
    assert (stack / "docker" / "versions.env").read_text() == "INVENTREE_TAG=1.8.0\n"

    local = checkout(tmp_path / "local")
    (local / "docker" / "versions.env").write_text("INVENTREE_TAG=1.9.0\n")
    (local / "untracked.txt").write_text("mine\n")
    before = git_state(local)
    script = f'kn_inventree_stack_prepare CANDIDATE HEAD "{local}"'
    result = run(tmp_path, script, **pin(remote))
    assert result.returncode == 0, result.stderr
    assert (stack / ".kn-release").read_text() == f"release=HEAD\ncommit={head(local, 'HEAD')}\n"
    assert (stack / "docker" / "versions.env").read_text() == "INVENTREE_TAG=1.7.6\n"
    assert git_state(local) == before
    assert not any(line.startswith("pins|") for line in calls(tmp_path))


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ('"" ""', "RELEASE="),
        ('"--upload-pack=x" ""', "RELEASE="),
        ('HEAD "vl-itree"', "absolute path"),
        ('HEAD "{tmp}"', "not a git checkout"),
        ('no-such-ref "{local}"', "has no release no-such-ref"),
    ],
)
def test_a_candidate_needs_a_release_and_a_git_checkout(
    tmp_path: Path, arguments: str, message: str
) -> None:
    local = checkout(tmp_path / "local")
    plain = tmp_path / "plain"
    plain.mkdir()
    script = "kn_inventree_stack_prepare CANDIDATE " + arguments.format(tmp=plain, local=local)
    result = run(tmp_path, script, KN_TEST_PIN_REPOSITORY=str(tmp_path / "absent"))

    assert result.returncode == 1
    assert message in result.stderr
    assert not (tmp_path / "data" / "inventree-candidate" / "vl-itree" / ".env").exists()


def test_reset_deletes_the_data_and_secrets_and_keeps_the_release(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    assert _prepare(tmp_path, remote).returncode == 0
    stack = _stack(tmp_path)
    secrets = stack.parent / "secrets"
    (stack / ".data" / "volume").mkdir(parents=True)
    secrets.mkdir()
    (secrets / "token").write_text("inv-old\n")
    env = (stack / ".env").read_text()
    result = run(tmp_path, "kn_inventree_stack_reset DEV")

    assert result.returncode == 0, result.stderr
    assert calls(tmp_path)[-1] == f"itree|{stack}|down"
    assert not (stack / ".data").exists() and not secrets.exists()
    assert (stack / ".env").read_text() == env and (stack / "scripts" / "itree.sh").is_file()
    assert "make inventree-dev-up" in result.stdout


@pytest.mark.skipif(os.geteuid() == 0, reason="root deletes files of any owner")
@pytest.mark.parametrize("deleted", [True, False])
def test_reset_deletes_files_of_another_owner_in_a_container(tmp_path: Path, deleted: bool) -> None:
    remote = checkout(tmp_path / "remote")
    assert _prepare(tmp_path, remote).returncode == 0
    stack = _stack(tmp_path)
    with (stack / "docker" / "versions.env").open("a") as pins:
        pins.write("POSTGRES_TAG=17.12\nPOSTGRES_DIGEST=sha256:0123\n")
    # A directory the user cannot change stands for files that vl-itree 2.0.0 wrote as root.
    locked = stack / ".data" / "volume" / "pgdb"
    locked.mkdir(parents=True)
    (locked / "PG_VERSION").write_text("17\n")
    locked.chmod(0o500)
    env = {"KN_TEST_RUN_DELETES": str(stack / ".data")} if deleted else {}
    try:
        result = run(tmp_path, "kn_inventree_stack_reset DEV", **env)
    finally:
        if locked.exists():
            locked.chmod(0o700)

    assert result.returncode == (0 if deleted else 1), result.stderr
    docker = [line for line in calls(tmp_path) if line.startswith("docker|")]
    assert len(docker) == 1
    assert (
        f"run --rm --network none --entrypoint rm -v {stack}:/stack"
        " postgres:17.12@sha256:0123 -rf /stack/.data"
    ) in docker[0]
    assert (stack / ".data").exists() is not deleted


def test_reset_refuses_a_stack_that_names_another_instance(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    assert _prepare(tmp_path, remote).returncode == 0
    stack = _stack(tmp_path)
    (stack / ".data").mkdir()
    env = stack / ".env"
    env.write_text(env.read_text().replace("ITREE_INSTANCE=kn-inventree-dev", "ITREE_INSTANCE="))
    result = run(tmp_path, "kn_inventree_stack_reset DEV")

    assert result.returncode == 1 and "refusing to act" in result.stderr
    assert (stack / ".data").is_dir()
    assert calls(tmp_path)[-1] == f"itree|{stack}|check"


def test_instance_checks_reach_kn_stacks_with_their_own_access(tmp_path: Path) -> None:
    script = (
        'kn_inventree_stack_check() { printf "stack|%s\\n" "$1" >>"$KN_TEST_CALLS"; }\n'
        'kn_inventree_check() { printf "check|%s\\n" "$1" >>"$KN_TEST_CALLS"; }\n'
        "kn_inventree_instance_check kn-inventree-dev && kn_inventree_instance_check vl-itree &&"
        " kn_inventree_instance_check ''"
    )
    result = run(tmp_path, script)
    assert result.returncode == 0, result.stderr
    assert calls(tmp_path) == ["stack|DEV", "check|vl-itree", "check|"]
    other = run(tmp_path, "kn_inventree_instance_check kn-inventree-owner")
    assert other.returncode == 1 and "not a KN stack" in other.stderr


def test_the_dev_check_uses_the_tracked_profile_and_the_stacks_secrets(tmp_path: Path) -> None:
    script = (
        'kn_inventree_check() { printf "check|%s|%s|%s|%s\\n" "$1" "$KN_INVENTREE_URL"'
        ' "$KN_INVENTREE_CA_FILE" "$KN_INVENTREE_TOKEN_FILE" >>"$KN_TEST_CALLS"; }\n'
        "kn_inventree_stack_check DEV && kn_inventree_stack_check TEST"
    )
    owner = {"KN_INVENTREE_URL": "https://inventree.localhost:18443", "KN_INVENTREE_CA_SHA256": "0"}
    result = run(tmp_path, script, **owner)

    assert result.returncode == 0, result.stderr
    dev = tmp_path / "data" / "inventree-dev" / "secrets"
    test = tmp_path / "data" / "inventree-test" / "secrets"
    assert calls(tmp_path) == [
        f"check|kn-inventree-dev|https://inventree-dev.localhost:48443|{dev}/root-ca.crt"
        f"|{dev}/token",
        f"check||https://inventree-test.localhost:28443|{test}/root-ca.crt|{test}/token",
    ]


def test_a_saved_checkout_path_gets_a_notice(tmp_path: Path) -> None:
    quiet = run(tmp_path, "kn_inventree_notice")
    assert (quiet.returncode, quiet.stderr) == (0, "")
    told = run(tmp_path, "kn_inventree_notice", KN_VL_ITREE_DIR=str(tmp_path / "vl-itree"))
    assert told.returncode == 0
    assert "NOTICE: KN_VL_ITREE_DIR is set (.env) but no longer used" in told.stderr
