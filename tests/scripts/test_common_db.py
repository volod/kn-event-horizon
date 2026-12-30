"""Database helpers in scripts/shared/common.sh, run against a stubbed docker command."""

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

from tests.garbage_guard import tmp_environment
from tests.worker_sizing import GIB, INTEGRATION, Resources, size_workers

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "scripts" / "shared" / "common.sh"
COMPOSE_FILE = ROOT / "deploy" / "compose.yaml"
PASSWORD_HEX = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_HOST_PORT = "15432"
PRINT_TEST_ENV = (
    'kn_db_test_env && printf "%s\\n%s\\n" '
    '"$KN_TEST_DATABASE_URL" "$KN_TEST_DATABASE_PASSWORD_FILE"'
)

# Records each call as "<uid>:<gid>|<password file>|<host port>|<arguments>" and fakes outcomes.
DOCKER_STUB = r"""
docker() {
  printf '%s|%s|%s|%s\n' "${KN_UID:-}:${KN_GID:-}" "${KN_POSTGRES_PASSWORD_FILE:-}" \
    "${KN_POSTGRES_HOST_PORT:-}" "$*" >>"$KN_TEST_CALLS"
  case " $* " in
    *" compose version "*) return "${KN_TEST_COMPOSE_STATUS:-0}" ;;
    *" up "*) return "${KN_TEST_UP_STATUS:-0}" ;;
    *" logs "*) echo "LOG TAIL" ;;
  esac
  return 0
}
"""


def _run(tmp_path: Path, script: str, **env: str) -> subprocess.CompletedProcess[str]:
    calls = tmp_path / "calls.log"
    calls.touch()
    environment = {
        "PATH": os.environ["PATH"],
        **tmp_environment(),
        "DATA_DIR": str(tmp_path / "data"),
        "KN_TEST_CALLS": str(calls),
        **env,
    }
    return subprocess.run(
        ["bash", "-c", f'source "{COMMON}"\n{DOCKER_STUB}\n{script}'],
        env=environment,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


def _calls(tmp_path: Path) -> list[str]:
    return (tmp_path / "calls.log").read_text().splitlines()


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_password_is_created_private_and_random_at_the_default_location(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_db_ensure_password")

    assert result.returncode == 0, result.stderr
    secret = tmp_path / "data" / "secrets" / "postgres-password"
    assert PASSWORD_HEX.match(secret.read_text())
    assert _mode(secret) == 0o600
    assert _mode(secret.parent) == 0o700
    assert secret.read_text() not in result.stdout + result.stderr

    other = _run(tmp_path, "kn_db_ensure_password", DATA_DIR=str(tmp_path / "other"))
    assert other.returncode == 0, other.stderr
    assert (tmp_path / "other" / "secrets" / "postgres-password").read_text() != secret.read_text()


def test_existing_password_is_kept(tmp_path: Path) -> None:
    secret = tmp_path / "data" / "secrets" / "postgres-password"
    secret.parent.mkdir(parents=True)
    secret.write_text("chosen-by-owner")

    result = _run(tmp_path, "kn_db_ensure_password")

    assert result.returncode == 0, result.stderr
    assert secret.read_text() == "chosen-by-owner"


@pytest.mark.parametrize("empty", [False, True])
def test_missing_configured_or_empty_password_file_is_refused(tmp_path: Path, empty: bool) -> None:
    configured = tmp_path / "configured" / "password"
    if empty:
        configured.parent.mkdir()
        configured.touch()

    result = _run(tmp_path, "kn_db_ensure_password", KN_POSTGRES_PASSWORD_FILE=str(configured))

    assert result.returncode == 1
    assert "missing or empty" in result.stderr
    assert configured.exists() is empty


def test_relative_password_file_resolves_from_the_project_root(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_db_password_file", KN_POSTGRES_PASSWORD_FILE="local/password")

    assert result.stdout.strip() == str(ROOT / "local" / "password")


def test_compose_refuses_to_run_as_root(tmp_path: Path) -> None:
    root_id = 'id() { if [ "$1" = -u ]; then echo 0; else command id "$@"; fi; }\n'

    result = _run(tmp_path, root_id + "kn_compose ps")

    assert result.returncode == 1
    assert "not root" in result.stderr
    assert _calls(tmp_path) == []


def test_compose_requires_the_compose_plugin(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_compose ps", KN_TEST_COMPOSE_STATUS="1")

    assert result.returncode == 1
    assert "Compose v2" in result.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="the helpers refuse to run as root")
@pytest.mark.parametrize(
    ("configured", "expected"), [("", DEFAULT_HOST_PORT), ("1", "1"), ("25432", "25432")]
)
def test_compose_passes_the_host_port_with_a_non_standard_default(
    tmp_path: Path, configured: str, expected: str
) -> None:
    result = _run(tmp_path, "kn_compose ps", KN_POSTGRES_HOST_PORT=configured)

    assert result.returncode == 0, result.stderr
    calls = [call for call in _calls(tmp_path) if "compose version" not in call]
    assert [call.split("|")[2] for call in calls] == [expected]


@pytest.mark.skipif(os.geteuid() == 0, reason="the helpers refuse to run as root")
@pytest.mark.parametrize("command", ["kn_db_up", "kn_db_down"])
@pytest.mark.parametrize("port", ["0", "015432", "65536", "123456", "5432x", "-1", " 15432"])
def test_invalid_host_port_is_refused_before_docker_runs(
    tmp_path: Path, command: str, port: str
) -> None:
    result = _run(tmp_path, command, KN_POSTGRES_HOST_PORT=port)

    assert result.returncode == 1
    assert f"KN_POSTGRES_HOST_PORT must be a port from 1 to 65535, got '{port}'" in result.stderr
    assert _calls(tmp_path) == []
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize(("configured", "expected"), [("", DEFAULT_HOST_PORT), ("25432", "25432")])
def test_test_env_names_the_loopback_port_and_the_password_file(
    tmp_path: Path, configured: str, expected: str
) -> None:
    result = _run(tmp_path, PRINT_TEST_ENV, KN_POSTGRES_HOST_PORT=configured)

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        f"postgresql://postgres@127.0.0.1:{expected}/kn",
        str(tmp_path / "data" / "secrets" / "postgres-password"),
    ]
    assert _calls(tmp_path) == []


def test_test_env_uses_the_configured_password_file(tmp_path: Path) -> None:
    result = _run(tmp_path, PRINT_TEST_ENV, KN_POSTGRES_PASSWORD_FILE="local/password")

    assert result.stdout.splitlines()[1] == str(ROOT / "local" / "password")


def test_test_env_refuses_an_invalid_port(tmp_path: Path) -> None:
    result = _run(tmp_path, PRINT_TEST_ENV, KN_POSTGRES_HOST_PORT="5432x")

    assert result.returncode == 1
    assert "KN_POSTGRES_HOST_PORT must be a port" in result.stderr
    assert result.stdout == ""


@pytest.mark.skipif(os.geteuid() == 0, reason="the helpers refuse to run as root")
def test_db_up_prepares_a_private_volume_then_waits_and_bootstraps(tmp_path: Path) -> None:
    result = _run(tmp_path, 'kn_db_govern() { echo "GOVERN $*"; }; kn_db_up')

    assert result.returncode == 0, result.stderr
    assert _mode(tmp_path / "data" / "postgres") == 0o700
    calls = [call for call in _calls(tmp_path) if "compose version" not in call]
    assert len(calls) == 1
    identity, password_file, port, up = calls[0].split("|")
    assert identity == f"{os.getuid()}:{os.getgid()}"
    assert password_file == str(tmp_path / "data" / "secrets" / "postgres-password")
    assert port == DEFAULT_HOST_PORT
    assert up == f"compose --file {COMPOSE_FILE} up --detach --wait --wait-timeout 180 postgres"
    assert "GOVERN upgrade" in result.stdout
    assert f"127.0.0.1:{DEFAULT_HOST_PORT}" in result.stdout
    assert password_file in result.stdout


@pytest.mark.skipif(os.geteuid() == 0, reason="the helpers refuse to run as root")
def test_db_up_shows_the_log_and_skips_bootstrap_when_unhealthy(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_db_up", KN_TEST_UP_STATUS="1")

    assert result.returncode == 1
    assert "LOG TAIL" in result.stdout + result.stderr
    assert f"127.0.0.1:{DEFAULT_HOST_PORT} is in use" in result.stderr
    assert "make db-reset" in result.stderr
    assert not any(" exec " in call for call in _calls(tmp_path))


@pytest.mark.parametrize("data_dir", ["", "/", "relative/data"])
def test_reset_refuses_an_unsafe_data_dir(tmp_path: Path, data_dir: str) -> None:
    result = _run(tmp_path, "kn_db_reset", DATA_DIR=data_dir)

    assert result.returncode == 1
    assert "DATA_DIR must be an absolute path" in result.stderr
    assert _calls(tmp_path) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="the helpers refuse to run as root")
def test_reset_replaces_only_the_database_volume(tmp_path: Path) -> None:
    data = tmp_path / "data"
    (data / "postgres" / "18").mkdir(parents=True)
    (data / "postgres" / "18" / "PG_VERSION").write_text("18")
    (data / "raw").mkdir()
    (data / "raw" / "keep.warc").write_text("archive")
    secret = data / "secrets" / "postgres-password"
    secret.parent.mkdir()
    secret.write_text("kept")

    result = _run(tmp_path, "kn_db_govern() { return 0; }; kn_db_reset")

    assert result.returncode == 0, result.stderr
    assert list((data / "postgres").iterdir()) == []
    assert (data / "raw" / "keep.warc").read_text() == "archive"
    assert secret.read_text() == "kept"
    commands = [call.split("|")[3] for call in _calls(tmp_path) if "compose version" not in call]
    assert commands[0] == f"compose --file {COMPOSE_FILE} down"
    assert " up " in f" {commands[1]} "


def test_reset_refuses_a_released_environment_before_docker(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_db_reset", KN_ENVIRONMENT="released")
    assert result.returncode == 1
    assert "released environment" in result.stderr
    assert _calls(tmp_path) == []


# The database lifecycle around a command, with kn_db_up and kn_db_down replaced by recorders.
LIFECYCLE_STUBS = """
kn_db_up() { echo up >>"$KN_TEST_CALLS"; return "${KN_TEST_UP_STATUS:-0}"; }
kn_db_down() { echo down >>"$KN_TEST_CALLS"; }
kn_db_running() { [ "${KN_TEST_RUNNING:-0}" = 1 ]; }
kn_db_in_use() { [ "${KN_TEST_IN_USE:-0}" = 1 ]; }
run_tests() { echo "tests $KN_TEST_DATABASE_URL" >>"$KN_TEST_CALLS"; return "${KN_TEST_STATUS:-0}"; }
"""
WITH_DATABASE = f"{LIFECYCLE_STUBS}\nkn_with_test_database run_tests"
TESTS_CALL = f"tests postgresql://postgres@127.0.0.1:{DEFAULT_HOST_PORT}/kn"


@pytest.mark.parametrize("status", ["0", "1"])
def test_a_stopped_database_is_started_for_the_run_and_stopped_after_it(
    tmp_path: Path, status: str
) -> None:
    result = _run(tmp_path, WITH_DATABASE, KN_TEST_STATUS=status)

    assert result.returncode == int(status), result.stderr
    assert _calls(tmp_path) == ["up", TESTS_CALL, "down"]
    assert "Stopped the database that this run started." in result.stdout


def test_a_started_database_stays_up_while_another_run_uses_it(tmp_path: Path) -> None:
    result = _run(tmp_path, WITH_DATABASE, KN_TEST_IN_USE="1", KN_TEST_STATUS="1")

    assert result.returncode == 1
    assert _calls(tmp_path) == ["up", TESTS_CALL]
    assert "make db-down" in result.stdout


def test_a_running_database_is_used_and_left_running(tmp_path: Path) -> None:
    result = _run(tmp_path, WITH_DATABASE, KN_TEST_RUNNING="1", KN_TEST_STATUS="1")

    assert result.returncode == 1
    assert _calls(tmp_path) == [TESTS_CALL]


def test_a_database_that_fails_to_start_is_stopped_and_no_test_runs(tmp_path: Path) -> None:
    result = _run(tmp_path, WITH_DATABASE, KN_TEST_UP_STATUS="1")

    assert result.returncode == 1
    assert _calls(tmp_path) == ["up", "down"]


def test_an_interrupted_run_stops_the_database_it_started(tmp_path: Path) -> None:
    script = f"{LIFECYCLE_STUBS}\nrun_tests() {{ kill -INT $$; sleep 1; }}\nkn_with_test_database run_tests"
    result = _run(tmp_path, script)

    assert result.returncode == 130
    assert _calls(tmp_path) == ["up", "down"]


def test_running_state_comes_from_the_compose_service(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_db_running")

    assert result.returncode == 1
    assert _calls(tmp_path)[-1].endswith("ps --status running --quiet postgres")


@pytest.mark.parametrize("cpus", [1, 12, 16, 32, 64, 128])
def test_the_connection_limit_lets_every_cpu_run_a_database_worker(
    tmp_path: Path, cpus: int
) -> None:
    result = _run(tmp_path, f"kn_db_max_connections {cpus}")

    assert result.returncode == 0, result.stderr
    # The run holds one connection itself while it asks for the free ones.
    resources = Resources(cpus, 512 * GIB, free_connections=int(result.stdout) - 1)
    assert size_workers(resources, INTEGRATION).workers == cpus


def test_the_connection_limit_is_bounded_and_can_be_set(tmp_path: Path) -> None:
    assert _run(tmp_path, "kn_db_max_connections 1").stdout == "100\n"
    assert _run(tmp_path, "kn_db_max_connections 999").stdout == "800\n"
    setting = {"KN_POSTGRES_MAX_CONNECTIONS": "250"}
    assert _run(tmp_path, "kn_db_max_connections 16", **setting).stdout == "250\n"
    refused = _run(tmp_path, "kn_compose ps", KN_POSTGRES_MAX_CONNECTIONS="many")
    assert refused.returncode == 1
    assert "KN_POSTGRES_MAX_CONNECTIONS must be a number" in refused.stderr
    assert not _calls(tmp_path)


def test_db_up_creates_separate_private_login_secrets(tmp_path: Path) -> None:
    result = _run(tmp_path, "kn_db_govern() { :; }; kn_db_up")
    assert result.returncode == 0
    secrets = tmp_path / "data" / "secrets"
    files = [secrets / f"{name}-password" for name in ("postgres", "loader", "reader")]
    assert len({file.read_text() for file in files}) == len(files)
    for file in files:
        assert _mode(file) == 0o600
        assert file.read_text() not in result.stdout + result.stderr


@pytest.mark.parametrize("action", ["upgrade", "rebuild"])
def test_a_deployment_creates_the_login_passwords_that_it_applies(
    tmp_path: Path, action: str
) -> None:
    """A database from before the separate logins has no files for them until its next start."""
    kn = tmp_path / "project" / ".venv" / "bin" / "kn"
    kn.parent.mkdir(parents=True)
    kn.write_text(
        '#!/bin/sh\ncat "$KN_LOADER_PASSWORD_FILE" "$KN_READER_PASSWORD_FILE" >/dev/null\n'
    )
    kn.chmod(0o755)
    secrets = tmp_path / "data" / "secrets"
    script = f'PROJECT_ROOT="{tmp_path / "project"}"; kn_db_govern '

    assert _run(tmp_path, script + "verify").returncode != 0
    assert not secrets.exists()
    result = _run(tmp_path, script + action)
    assert result.returncode == 0, result.stderr
    assert {path.name for path in secrets.iterdir()} == {"loader-password", "reader-password"}

    configured = str(tmp_path / "missing")
    refused = _run(tmp_path, script + action, KN_LOADER_PASSWORD_FILE=configured)
    assert refused.returncode != 0 and configured in refused.stderr
