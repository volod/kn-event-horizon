"""The named InvenTree stacks (test and candidate) in scripts/shared/inventree-stacks.sh and
inventree-testing.sh, run against a fake vl-itree release and stubbed tools."""

from pathlib import Path

import pytest

from tests.scripts.inventree_shell_support import (
    RELEASE_TAG,
    ROOT,
    TOKEN,
    calls,
    checkout,
    commit,
    head,
    mode,
    run,
)

TEST_LINES = (
    "INVENTREE_HTTP_PORT=28080",
    "INVENTREE_HTTPS_PORT=28443",
    "INVENTREE_SITE_URL=https://inventree-test.localhost:28443",
    "INVENTREE_DB_HOST_PORT=25433",
    "ITREE_INSTANCE=kn-inventree-test",
)
CANDIDATE_LINES = (
    "INVENTREE_SITE_URL=https://inventree-candidate.localhost:38443",
    "INVENTREE_HTTPS_PORT=38443",
    "INVENTREE_DB_HOST_PORT=35433",
    "ITREE_INSTANCE=kn-inventree-candidate",
)
DEPLOYED = ("Makefile", "make", "scripts", "docker", ".env.example")


def _stack(tmp_path: Path, name: str = "inventree-test") -> Path:
    return tmp_path / "data" / name / "vl-itree"


def _prepared(tmp_path: Path) -> tuple[Path, Path]:
    repo = checkout(tmp_path)
    result = run(
        tmp_path,
        f'kn_inventree_stack_prepare TEST "{repo}"',
        KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG),
    )
    assert result.returncode == 0, result.stderr
    return repo, _stack(tmp_path)


def test_the_test_stack_extracts_the_pinned_release_tag(tmp_path: Path) -> None:
    repo, stack = _prepared(tmp_path)

    assert sorted(path.name for path in stack.iterdir()) == sorted(
        [*DEPLOYED, ".env", ".kn-release"]
    )
    assert (
        stack / ".kn-release"
    ).read_text() == f"release={RELEASE_TAG}\ncommit={head(repo, RELEASE_TAG)}\n"
    env = stack / ".env"
    assert mode(env) == 0o600
    assert all(line in env.read_text().splitlines() for line in TEST_LINES)
    assert f"pins|{stack.parent}/" in "\n".join(calls(tmp_path))
    assert f"itree|{stack}|check" in calls(tmp_path)
    assert not (repo / ".env").exists()
    assert not list(stack.parent.glob("release.*"))


def test_a_rerun_takes_the_tagged_files_and_keeps_env_and_data(tmp_path: Path) -> None:
    repo, stack = _prepared(tmp_path)
    (repo / "docker" / "versions.env").write_text("INVENTREE_TAG=9.9.9\n")
    commit(repo, "after the release")
    (stack / ".data" / "volume").mkdir(parents=True)
    (stack / "docker" / "stale.yml").write_text("removed on a rerun\n")
    password = (stack / ".env").read_text()
    again = run(
        tmp_path,
        f'kn_inventree_stack_prepare TEST "{repo}"',
        KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG),
    )

    assert again.returncode == 0, again.stderr
    assert (stack / ".env").read_text() == password
    assert (stack / ".data" / "volume").is_dir()
    assert (stack / "docker" / "versions.env").read_text() == "INVENTREE_TAG=1.7.6\n"
    assert not (stack / "docker" / "stale.yml").exists()


def test_a_stack_from_before_its_own_host_name_is_moved_by_preparing_it_again(
    tmp_path: Path,
) -> None:
    repo, stack = _prepared(tmp_path)
    env = stack / ".env"
    current = env.read_text()
    site = "INVENTREE_SITE_URL=https://inventree-test.localhost:28443"
    old = "INVENTREE_SITE_URL=https://localhost:28443"
    env.write_text(current.replace(site, old))
    refused = run(tmp_path, "kn_inventree_stack_check TEST")
    assert refused.returncode == 1 and "inventree-test-prepare" in refused.stderr
    script = f'kn_inventree_stack_prepare TEST "{repo}"'
    moved = run(tmp_path, script, KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG))
    assert moved.returncode == 0, moved.stderr
    assert (env.read_text(), mode(env)) == (current, 0o600)
    # A URL that KN did not write is never replaced.
    env.write_text(current.replace(site, "INVENTREE_SITE_URL=https://other.lan:28443"))
    kept = run(tmp_path, script, KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG))
    assert kept.returncode == 1 and f"must set {site}" in kept.stderr


def test_the_test_stack_refuses_another_commit_other_pins_or_a_missing_tag(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    script = f'kn_inventree_stack_prepare TEST "{repo}"'
    moved = run(tmp_path, script, KN_TEST_PIN_COMMIT="0" * 40)
    assert moved.returncode == 1 and "deploy/versions.yaml pins" in moved.stderr
    pins = run(
        tmp_path, script, KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG), KN_TEST_PINS_STATUS="1"
    )
    assert pins.returncode == 1 and "cannot run as a named KN stack" in pins.stderr
    missing = run(tmp_path, script, KN_TEST_PIN_TAG="v0.0.1", KN_TEST_PIN_COMMIT="0" * 40)
    assert missing.returncode == 1 and "fetch --tags" in missing.stderr
    assert not (_stack(tmp_path) / ".env").exists()
    assert not list(_stack(tmp_path).parent.glob("release.*"))


def test_a_release_without_instance_names_is_refused(tmp_path: Path) -> None:
    repo = checkout(tmp_path, defaults="INVENTREE_DB_HOST_PORT=\n")
    result = run(
        tmp_path,
        f'kn_inventree_stack_prepare TEST "{repo}"',
        KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG),
    )

    assert result.returncode == 1
    assert "cannot run as a named KN stack" in result.stderr
    missing = run(tmp_path, "kn_inventree_stack_run TEST up")
    assert missing.returncode == 1 and "inventree-test-prepare" in missing.stderr


def test_the_candidate_is_any_named_release_on_its_own_ports(tmp_path: Path) -> None:
    repo = checkout(tmp_path)
    (repo / "docker" / "versions.env").write_text("INVENTREE_TAG=1.8.0\n")
    branch = commit(repo, "candidate")
    unnamed = run(tmp_path, f'kn_inventree_stack_prepare CANDIDATE "{repo}"')
    assert unnamed.returncode == 1 and "RELEASE=" in unnamed.stderr
    result = run(tmp_path, f'kn_inventree_stack_prepare CANDIDATE "{repo}" HEAD')

    assert result.returncode == 0, result.stderr
    stack = _stack(tmp_path, "inventree-candidate")
    assert all(line in (stack / ".env").read_text().splitlines() for line in CANDIDATE_LINES)
    assert (stack / ".kn-release").read_text() == f"release=HEAD\ncommit={branch}\n"
    assert (stack / "docker" / "versions.env").read_text() == "INVENTREE_TAG=1.8.0\n"
    assert not any(line.startswith("pins|") for line in calls(tmp_path))
    run(tmp_path, "kn_inventree_stack_run CANDIDATE up")
    assert calls(tmp_path)[-1] == f"itree|{stack}|up"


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
def test_a_named_stack_never_overlaps_the_checkout(tmp_path: Path, data_dir: str) -> None:
    if data_dir == "inside":
        repo = checkout(tmp_path)
        data = repo / "data"
    else:
        repo = checkout(tmp_path / "data" / "inventree-test")
        data = tmp_path / "data"
    launcher = (repo / "scripts" / "itree.sh").read_text()
    result = run(
        tmp_path,
        f'kn_inventree_stack_prepare TEST "{repo}"',
        DATA_DIR=str(data),
        KN_TEST_PIN_COMMIT=head(repo, RELEASE_TAG),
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


def test_the_seed_writer_exists_only_in_the_named_stack(tmp_path: Path) -> None:
    _prepared(tmp_path)
    foreign = run(tmp_path, "kn_inventree_seed TEST", KN_TEST_PROJECT="docker")
    assert foreign.returncode == 1 and "not a container of kn-inventree-test" in foreign.stderr
    assert not any("exec" in line for line in calls(tmp_path))
    dev = run(tmp_path, "kn_inventree_seed DEV")
    assert dev.returncode == 1 and "not a named InvenTree stack" in dev.stderr

    python = tmp_path / "python"
    python.write_text('#!/bin/sh\nprintf "python|%s\\n" "$*" >>"$KN_TEST_CALLS"\n')
    python.chmod(0o755)
    script = f'kn_inventree_python() {{ echo "{python}"; }}\nkn_inventree_seed TEST --verify-only'
    seeded = run(tmp_path, script)

    assert seeded.returncode == 0, seeded.stderr
    secrets = tmp_path / "data" / "inventree-test" / "secrets"
    token = secrets / "seed-token"
    assert token.read_text() == TOKEN + "\n" and mode(token) == 0o600
    writer = [line for line in calls(tmp_path) if "exec" in line]
    assert len(writer) == 1 and "|rights=view add change|" in writer[0]
    assert "kn-inventree-test-server" in writer[0] and "-e KN_STAFF" in writer[0]
    seed = [line for line in calls(tmp_path) if line.startswith("python|")]
    assert seed == [
        "python|-m kn.interchange.inventree.seed_command --url https://inventree-test.localhost:28443"
        f" --ca-file {secrets / 'root-ca.crt'} --token-file {token}"
        f" --catalogue {ROOT / 'tests/fixtures/inventree/seed/catalogue.json'} --verify-only"
    ]
    assert all(TOKEN not in line for line in calls(tmp_path))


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


def test_a_run_starts_the_stopped_test_stack_and_stops_it_after(tmp_path: Path) -> None:
    _prepared(tmp_path)
    (tmp_path / "calls.log").write_text("")
    status, steps = _lifecycle(tmp_path)

    assert status == 0
    assert steps == ["itree|up", "ready", "tests", "itree|down"]


def test_a_running_test_stack_stays_up(tmp_path: Path) -> None:
    _prepared(tmp_path)
    (tmp_path / "calls.log").write_text("")
    status, steps = _lifecycle(tmp_path, KN_TEST_RUNNING="1")

    assert status == 0
    assert steps == ["ready", "tests"]


@pytest.mark.parametrize(
    ("env", "expected"), [({"KN_TEST_STATUS": "3"}, 3), ({"KN_TEST_READY_STATUS": "1"}, 1)]
)
def test_a_failed_run_still_stops_the_stack_it_started(
    tmp_path: Path, env: dict[str, str], expected: int
) -> None:
    _prepared(tmp_path)
    (tmp_path / "calls.log").write_text("")
    status, steps = _lifecycle(tmp_path, **env)

    assert status == expected
    assert steps[0] == "itree|up" and steps[-1] == "itree|down"


def test_an_interrupted_run_stops_the_stack_it_started(tmp_path: Path) -> None:
    _prepared(tmp_path)
    (tmp_path / "calls.log").write_text("")
    script = f"{LIFECYCLE}\nrun_tests() {{ kill -INT $$; sleep 1; }}\nkn_with_inventree_test_stack run_tests"
    result = run(tmp_path, script)

    assert result.returncode == 130
    itree = [line.rsplit("|", 1)[1] for line in calls(tmp_path) if line.startswith("itree|")]
    assert itree == ["up", "down"]
