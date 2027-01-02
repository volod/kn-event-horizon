"""The named InvenTree stacks (test and candidate) in scripts/shared/inventree-stacks.sh and
inventree-testing.sh, run against a fake vl-itree release and stubbed tools."""

from pathlib import Path

import pytest

from tests.scripts.inventree_shell_support import (
    TOKEN,
    calls,
    checkout,
    pin,
    run,
)


def _stack(tmp_path: Path, name: str = "inventree-test") -> Path:
    return tmp_path / "data" / name / "vl-itree"


def _prepared(tmp_path: Path) -> tuple[Path, Path]:
    repo = checkout(tmp_path)
    result = run(tmp_path, "kn_inventree_stack_prepare TEST", **pin(repo))
    assert result.returncode == 0, result.stderr
    return repo, _stack(tmp_path)


def test_a_stack_with_another_site_url_is_refused_and_kept(tmp_path: Path) -> None:
    repo, stack = _prepared(tmp_path)
    env = stack / ".env"
    site = "INVENTREE_SITE_URL=https://inventree-test.localhost:28443"
    other = env.read_text().replace(site, "INVENTREE_SITE_URL=https://other.lan:28443")
    env.write_text(other)
    prepared = run(tmp_path, "kn_inventree_stack_prepare TEST", **pin(repo))
    assert prepared.returncode == 1 and f"must set {site}" in prepared.stderr
    assert env.read_text() == other


def test_the_test_stack_refuses_another_commit_other_pins_or_a_missing_tag(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    script = "kn_inventree_stack_prepare TEST"
    moved = run(tmp_path, script, **{**pin(repo), "KN_TEST_PIN_COMMIT": "0" * 40})
    assert moved.returncode == 1 and "deploy/versions.yaml pins" in moved.stderr
    pins = run(tmp_path, script, **pin(repo), KN_TEST_PINS_STATUS="1")
    assert pins.returncode == 1 and "cannot run as a named KN stack" in pins.stderr
    missing = run(tmp_path, script, **pin(repo), KN_TEST_PIN_TAG="v0.0.1")
    assert missing.returncode == 1 and "no release tag v0.0.1" in missing.stderr
    assert not (_stack(tmp_path) / ".env").exists()
    assert not list(_stack(tmp_path).parent.glob("release.*"))


@pytest.mark.parametrize(
    "edited", ["", "ITREE_INSTANCE=\n", "ITREE_INSTANCE=docker\n", "ITREE_DATA_DIR=/srv\n"]
)
def test_a_named_stack_refuses_to_act_on_another_instance(tmp_path: Path, edited: str) -> None:
    _, stack = _prepared(tmp_path)
    env = stack / ".env"
    lines = [line for line in env.read_text().splitlines() if "ITREE_INSTANCE" not in line]
    if edited.startswith("ITREE_DATA_DIR"):
        lines.append("ITREE_INSTANCE=kn-inventree-test")
    env.write_text("\n".join(lines) + "\n" + edited)
    before = calls(tmp_path)
    for script in (
        "kn_inventree_stack_run TEST down",
        "kn_inventree_seed TEST",
        "kn_with_inventree_test_stack true",
    ):
        result = run(tmp_path, script)
        assert result.returncode == 1, script
        assert "refusing to act on another InvenTree stack" in result.stderr
    assert calls(tmp_path) == before


@pytest.mark.parametrize("data_dir", ["inside", "same"])
def test_a_candidate_never_overlaps_its_local_checkout(tmp_path: Path, data_dir: str) -> None:
    if data_dir == "inside":
        repo = checkout(tmp_path)
        data = repo / "data"
    else:
        repo = checkout(tmp_path / "data" / "inventree-candidate")
        data = tmp_path / "data"
    launcher = (repo / "scripts" / "itree.sh").read_text()
    result = run(
        tmp_path, f'kn_inventree_stack_prepare CANDIDATE HEAD "{repo}"', DATA_DIR=str(data)
    )

    assert result.returncode == 1
    assert "set DATA_DIR elsewhere" in result.stderr
    assert (repo / "scripts" / "itree.sh").read_text() == launcher
    assert not (repo / ".env").exists()


def test_stack_access_uses_its_own_secrets_url_and_server(tmp_path: Path) -> None:
    _, stack = _prepared(tmp_path)
    result = run(tmp_path, "kn_inventree_stack_access TEST")

    assert result.returncode == 0, result.stderr
    secrets = tmp_path / "data" / "inventree-test" / "secrets"
    assert (secrets / "token").read_text() == TOKEN + "\n"
    assert not (tmp_path / "data" / "secrets" / "inventree" / "token").exists()
    assert "https://inventree-test.localhost:28443" in result.stdout
    log = "\n".join(calls(tmp_path))
    assert "kn-inventree-test-server" in log and "|rights=view|" in log
    assert f"itree|{stack}|export-ca {secrets / 'root-ca.crt'}" in log


LIFECYCLE = r"""
kn_inventree_test_ready() { printf 'ready\n' >>"$KN_TEST_CALLS"; return "${KN_TEST_READY_STATUS:-0}"; }
run_tests() { printf 'tests|%s\n' "${KN_TEST_INVENTREE_URL:-}" >>"$KN_TEST_CALLS"; return "${KN_TEST_STATUS:-0}"; }
"""


def _lifecycle(tmp_path: Path, command: str = "run_tests", **env: str) -> tuple[int, list[str]]:
    result = run(tmp_path, f"{LIFECYCLE}\nkn_with_inventree_test_stack {command}", **env)
    steps = [
        line.split("|")[0] + ("|" + line.rsplit("|", 1)[1] if line.startswith("itree|") else "")
        for line in calls(tmp_path)
        if not line.startswith("docker|")
    ]
    return result.returncode, steps
