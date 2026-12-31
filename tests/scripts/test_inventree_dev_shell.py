"""The development stack kn-inventree-dev and KN's release clone, without any vl-itree checkout."""

import subprocess
from pathlib import Path

from tests.scripts.inventree_shell_support import (
    GIT,
    RELEASE_TAG,
    calls,
    checkout,
    commit,
    pin,
    run,
)


def _stack(tmp_path: Path) -> Path:
    return tmp_path / "data" / "inventree-dev" / "vl-itree"


def _prepare(tmp_path: Path, remote: Path, **env: str) -> subprocess.CompletedProcess[str]:
    return run(tmp_path, "kn_inventree_stack_prepare DEV", **{**pin(remote), **env})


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
