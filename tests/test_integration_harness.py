"""No failure of the integration harness prints the database password."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.garbage_guard import nested_session_environment
from tests.integration.harness import (
    DATABASE_URL_VARIABLE,
    HarnessError,
    IntegrationDatabase,
)

ROOT = Path(__file__).resolve().parents[1]
SECRET = "s3cret-sentinel"


def _missing_socket(tmp_path: Path) -> str:
    """A server address that fails at once without the network: a socket directory with no socket."""
    return f"host={tmp_path} port=5432 dbname=kn user=postgres"


def _pytest(*arguments: str, **env: str) -> subprocess.CompletedProcess[str]:
    with nested_session_environment() as nested_tmp:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *arguments],
            env={
                "PATH": os.environ["PATH"],
                "PYTHONDONTWRITEBYTECODE": "1",
                **nested_tmp,
                **env,
            },
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )


def test_an_invalid_url_is_refused_without_quoting_it() -> None:
    with pytest.raises(HarnessError, match="not a libpq connection string") as error:
        IntegrationDatabase.from_environment({DATABASE_URL_VARIABLE: f"host=x {SECRET}"})

    assert SECRET not in str(error.value)


def test_a_failing_test_prints_its_database_argument_without_the_password(tmp_path: Path) -> None:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    module = tmp_path / "test_fails.py"
    module.write_text(
        "import pytest\n\nfrom tests.integration.harness import IntegrationDatabase\n\n\n"
        "@pytest.fixture\ndef database():\n"
        f"    return IntegrationDatabase('dbname=kn', {SECRET!r})\n\n\n"
        "def test_fails(database):\n    assert database.conninfo == 'other'\n"
    )

    result = _pytest("-c", str(tmp_path / "pytest.ini"), "--rootdir", str(tmp_path), str(module))

    assert result.returncode == 1, result.stdout + result.stderr
    assert "database = IntegrationDatabase(conninfo='dbname=kn')" in result.stdout
    assert SECRET not in result.stdout + result.stderr


def test_an_unreachable_database_fails_with_a_hint_and_no_password(tmp_path: Path) -> None:
    database = IntegrationDatabase(_missing_socket(tmp_path), SECRET)

    with pytest.raises(HarnessError, match="cannot connect to the integration database") as error:
        database.check()

    assert "make db-up" in str(error.value)
    assert SECRET not in str(error.value)
