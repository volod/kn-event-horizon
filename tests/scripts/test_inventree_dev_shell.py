"""The vl-itree checkout of a development host: its path, its release, and the setup command."""

import subprocess
from pathlib import Path

import pytest

from tests.scripts.inventree_shell_support import (
    GIT,
    RELEASE_TAG,
    TOKEN,
    calls,
    checkout,
    commit,
    head,
    run,
)


def _pin(repo: Path) -> dict[str, str]:
    """The manifest pins the release tag of REPO, which is also the repository to clone."""
    return {"KN_TEST_PIN_COMMIT": head(repo, RELEASE_TAG), "KN_TEST_PIN_REPOSITORY": str(repo)}


def _root(tmp_path: Path, env: str | None = None) -> Path:
    """A KN checkout of this host, with its own .env."""
    root = tmp_path / "kn checkout"
    root.mkdir()
    if env is not None:
        (root / ".env").write_text(env)
    return root


def _link(
    tmp_path: Path, root: Path, target: Path | str, remote: Path, command: str = "link"
) -> subprocess.CompletedProcess[str]:
    script = f'kn_inventree_dev_{command} "{target}"'
    return run(tmp_path, script, PROJECT_ROOT=str(root), **_pin(remote))


def _configured(tmp_path: Path, root: Path) -> str:
    """The path that a later command reads from .env."""
    script = f'. "{root}/.env"; kn_inventree_checkout ""'
    result = run(tmp_path, script, PROJECT_ROOT=str(root))
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_the_checkout_path_comes_from_the_environment_of_the_host(tmp_path: Path) -> None:
    root = tmp_path / "src" / "kn"
    root.mkdir(parents=True)
    default = checkout(root.parent)
    other = checkout(tmp_path / "elsewhere with space")
    script = "kn_inventree_checkout"
    for argument, configured, expected in (
        ("", "", default),
        ("", "../vl-itree/", default),
        ("", str(other), other),
        (str(other), str(default), other),
    ):
        result = run(
            tmp_path,
            f'{script} "{argument}"',
            PROJECT_ROOT=str(root),
            KN_VL_ITREE_DIR=configured,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout == f"{expected}\n"


def test_prepare_and_up_refuse_another_release_or_changed_release_files(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    pin = _pin(repo)
    (repo / "docker" / "defaults.env").write_text("ITREE_INSTANCE=\nCHANGED=1\n")
    changed = run(tmp_path, f'kn_inventree_dev_prepare "{repo}"', **_pin(repo))
    assert changed.returncode == 1 and "changed" in changed.stderr
    commit(repo, "later work")
    for script in ("kn_inventree_dev_prepare", "kn_inventree_dev_up"):
        later = run(tmp_path, f'{script} "{repo}"', **pin)
        assert later.returncode == 1
        assert "make inventree-dev-link" in later.stderr
    assert not (repo / ".env").exists()
    assert not [line for line in calls(tmp_path) if line.startswith("itree|")]


def test_up_and_down_run_the_launcher_of_the_checkout(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    script = 'kn_inventree_dev_up "" && kn_inventree_dev_down ""'
    missing = run(tmp_path, script, KN_VL_ITREE_DIR=str(repo), **_pin(repo))
    assert missing.returncode == 1 and "inventree-dev-prepare" in missing.stderr
    assert run(tmp_path, f'kn_inventree_dev_prepare "{repo}"', **_pin(repo)).returncode == 0
    result = run(tmp_path, script, KN_VL_ITREE_DIR=str(repo), **_pin(repo))
    assert result.returncode == 0, result.stderr
    assert calls(tmp_path)[-2:] == [f"itree|{repo}|up", f"itree|{repo}|down"]


def test_link_clones_the_release_and_saves_the_path(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    root = _root(tmp_path, "DATA_DIR=.data\n# KN_VL_ITREE_DIR=../vl-itree\n")
    target = tmp_path / "my $work" / "itree"
    result = run(
        tmp_path,
        'kn_inventree_dev_link "$KN_TEST_TARGET"',
        PROJECT_ROOT=str(root),
        KN_TEST_TARGET=str(target),
        **_pin(remote),
    )
    assert result.returncode == 0, result.stderr
    assert head(target, "HEAD") == head(remote, RELEASE_TAG)
    assert _configured(tmp_path, root) == str(target)
    assert (root / ".env").read_text().startswith("DATA_DIR=.data\n# KN_VL_ITREE_DIR=../vl-itree\n")


def test_link_replaces_the_saved_path_and_keeps_the_other_lines(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    root = _root(tmp_path, "KN_VL_ITREE_DIR=/old/host/vl-itree\nLOG_LEVEL=INFO")
    target = tmp_path / "itree"
    for _ in range(2):
        assert _link(tmp_path, root, target, remote).returncode == 0
    assert (root / ".env").read_text() == f"LOG_LEVEL=INFO\nKN_VL_ITREE_DIR={target}\n"


def test_link_follows_a_republished_tag(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    root, target = _root(tmp_path), tmp_path / "itree"
    assert _link(tmp_path, root, target, remote).returncode == 0
    (remote / "docs" / "README.md").write_text("republished\n")
    moved = commit(remote, "republished")
    subprocess.run([*GIT, "-C", str(remote), "tag", "-f", RELEASE_TAG], check=True)
    result = _link(tmp_path, root, target, remote)
    assert result.returncode == 0, result.stderr
    assert head(target, "HEAD") == head(target, RELEASE_TAG) == moved


def test_link_refuses_a_tag_that_the_manifest_does_not_pin(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    root, target = _root(tmp_path), tmp_path / "itree"
    env = {**_pin(remote), "KN_TEST_PIN_COMMIT": "0" * 40}
    result = run(tmp_path, f'kn_inventree_dev_link "{target}"', PROJECT_ROOT=str(root), **env)
    assert result.returncode == 1
    assert "deploy/versions.yaml pins" in result.stderr
    assert not (root / ".env").exists()


def test_link_keeps_changed_files_and_refuses_another_directory(tmp_path: Path) -> None:
    remote = checkout(tmp_path / "remote")
    root, target = _root(tmp_path), tmp_path / "itree"
    assert _link(tmp_path, root, target, remote).returncode == 0
    (target / "Makefile").write_text("mine\n")
    changed = _link(tmp_path, root, target, remote)
    assert changed.returncode == 1 and "changed" in changed.stderr
    assert (target / "Makefile").read_text() == "mine\n"
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "keep.txt").write_text("mine\n")
    refused = _link(tmp_path, root, foreign, remote)
    assert refused.returncode == 1 and "not a vl-itree checkout" in refused.stderr
    assert [path.name for path in foreign.iterdir()] == ["keep.txt"]
    relative = _link(tmp_path, root, "vl-itree", remote)
    assert relative.returncode == 1 and "absolute path" in relative.stderr


@pytest.mark.parametrize("given", [True, False])
def test_setup_links_starts_and_gives_access(tmp_path: Path, given: bool) -> None:
    remote = checkout(tmp_path / "remote")
    root, target = _root(tmp_path), tmp_path / "itree"
    # The fake KN checkout has no Python code for the access rules.
    script = "kn_inventree_access() { :; }\n"
    script += f'kn_inventree_dev_setup "{target if given else ""}"'
    env = {"PROJECT_ROOT": str(root), "KN_VL_ITREE_DIR": str(target), **_pin(remote)}
    result = run(tmp_path, script, **env)
    assert result.returncode == 0, result.stderr
    launched = [line for line in calls(tmp_path) if line.startswith("itree|")]
    assert launched[:2] == [f"itree|{target}|check", f"itree|{target}|up"]
    assert "https://inventree.localhost:18443" in result.stdout
    assert "update-ca-certificates" in result.stdout
    assert TOKEN not in result.stdout + result.stderr
    # Without an argument the configured path is used, and .env stays as it is.
    assert (root / ".env").exists() is given
