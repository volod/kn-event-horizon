"""Every `make inventree-*` target leaves a vl-itree checkout alone, even one that .env names.

The targets run through the real Makefile in a KN root of their own, whose .env still has the
retired KN_VL_ITREE_DIR. docker and curl are stubs on PATH, so nothing reaches a real stack.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from kn.interchange.inventree.release import load_release
from tests.garbage_guard import tmp_environment
from tests.scripts.inventree_shell_support import (
    LAUNCHER,
    RELEASE_TAG,
    ROOT,
    TOKEN,
    checkout,
    commit,
    git_state,
    head,
)

TARGET = re.compile(r"^(inventree-[a-z-]+):.*## ", re.MULTILINE)
TARGETS = TARGET.findall((ROOT / "Makefile").read_text(encoding="utf-8"))
# Each group runs in order in a root of its own, so that the groups run in parallel.
GROUPS = (
    "inventree-check",
    "inventree-write-",
    "inventree-dev-",
    "inventree-test-",
    "inventree-candidate-",
)
# The targets that must succeed with the stubs, so that a passing run shows the commands ran.
SUCCEEDS = {
    "inventree-dev-": ("inventree-dev-prepare", "inventree-dev-up", "inventree-dev-access"),
    "inventree-test-": ("inventree-test-prepare", "inventree-test-access"),
    "inventree-candidate-": ("inventree-candidate-prepare", "inventree-candidate-reset"),
}
NOTICE = "NOTICE: KN_VL_ITREE_DIR is set (.env) but no longer used"
# docker answers like a server of no KN stack: inspect names a foreign Compose project, so the seed
# stops before it sends a request. curl answers the check like a view-only instance.
DOCKER = """#!/bin/bash
printf 'docker|%s\\n' "$*" >>"$KN_TEST_CALLS"
case "$1" in
  ps) exit 0 ;;
  inspect) echo docker; exit 0 ;;
esac
[ "${KN_ISSUE:-}" = 1 ] && printf 'KN_TOKEN=%s\\n' "$KN_TEST_TOKEN"
echo KN_ACCESS_OK
"""
CURL = """#!/bin/bash
printf 'curl|%s\\n' "$*" >>"$KN_TEST_CALLS"
case "${*: -1}" in
  */api/) echo '{"apiVersion": 570, "version": "1.7.6"}' ;;
  */api/user/me/roles/)
    echo '{"username": "kn-exchange", "roles": {"part": ["view"], "part_category": ["view"],'\
' "purchase_order": ["view"]}}' ;;
  */api/user/me/) echo 200 ;;
esac
"""


def _kn_root(tmp_path: Path, remote: Path, owner: Path) -> Path:
    """A KN root with the real code, a manifest that pins REMOTE, and a .env naming OWNER."""
    root = tmp_path / "src" / "kn"
    root.mkdir(parents=True)
    for name in ("Makefile", "make", "scripts", "src", "interchange", "tests", ".venv"):
        (root / name).symlink_to(ROOT / name)
    manifest = yaml.safe_load((ROOT / "deploy" / "versions.yaml").read_text(encoding="utf-8"))
    vl_itree = manifest["inventree"]["vl_itree"]
    vl_itree.update(repository=str(remote), release=RELEASE_TAG, commit=head(remote, RELEASE_TAG))
    (root / "deploy").mkdir()
    (root / "deploy" / "versions.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    (root / ".env").write_text(f"DATA_DIR={tmp_path / 'data'}\nKN_VL_ITREE_DIR={owner}\n")
    return root


def _remote(tmp_path: Path) -> Path:
    """The manifest repository: a release whose image pins are those of the real manifest."""
    remote = checkout(tmp_path / "remote")
    pins = "".join(
        f"{name}_TAG={tag}\n{name}_DIGEST={digest}\n"
        for name, (tag, digest) in load_release(ROOT).pins.items()
    )
    (remote / "docker" / "versions.env").write_text(pins)
    commit(remote, "pins")
    subprocess.run(
        ["git", "-C", str(remote), "tag", "-f", RELEASE_TAG], check=True, capture_output=True
    )
    return remote


def _stubs(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in (("docker", DOCKER), ("curl", CURL)):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    return bin_dir


def test_every_target_is_in_a_group() -> None:
    assert len(TARGETS) > len(GROUPS)
    assert [target for target in TARGETS if not target.startswith(GROUPS)] == []


@pytest.mark.parametrize("group", GROUPS)
def test_no_inventree_target_touches_a_checkout_and_each_names_the_retired_setting(
    tmp_path: Path, group: str
) -> None:
    owner = checkout(tmp_path / "src")
    (owner / ".env").write_text("INVENTREE_DB_PASSWORD=owner-secret-value-0001\n")
    before = git_state(owner)
    root = _kn_root(tmp_path, _remote(tmp_path), owner)
    calls = tmp_path / "calls.log"
    calls.touch()
    env = {
        "PATH": f"{_stubs(tmp_path)}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        **tmp_environment(),
        "KN_TEST_CALLS": str(calls),
        "KN_TEST_TOKEN": TOKEN,
    }
    targets = [target for target in TARGETS if target.startswith(group)]
    results = {
        target: subprocess.run(
            ["make", "--no-print-directory", "-C", str(root), target, f"RELEASE={RELEASE_TAG}"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        for target in targets
    }

    assert git_state(owner) == before
    assert [target for target, result in results.items() if NOTICE not in result.stderr] == []
    assert str(owner) not in calls.read_text()
    for target in SUCCEEDS.get(group, ()):
        assert results[target].returncode == 0, results[target].stderr
    if group == "inventree-dev-":
        dev = tmp_path / "data" / "inventree-dev"
        assert f"itree|{dev / 'vl-itree'}|up" in calls.read_text()
        assert f"token in {dev / 'secrets' / 'token'}" in results["inventree-dev-access"].stdout
        assert LAUNCHER in (dev / "vl-itree" / "scripts" / "itree.sh").read_text()
