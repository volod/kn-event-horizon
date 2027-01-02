"""Deterministic subprocesses and ASCII evidence for bilingual acceptance."""

import json
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).with_name("fixtures")
LOCALES = ("en", "uk")
# Only ends a command that hangs. Twenty commands beside twenty test processes take much longer than
# one alone.
TIMEOUT_SECONDS = 120


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n", "ascii")


def run_cli(
    arguments: list[str], *, program: Sequence[str] = ("-m", "kn.cli"), **environment: str
) -> dict[str, object]:
    # Never inherit a connection, password file, user locale, diagnostic level, or external Python
    # module path. `program` replaces `-m kn.cli` for a fixture entry point around `kn.cli.main`.
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("KN_") and key not in {"LOG_LEVEL", "PYTHONPATH", "PYTHONHOME"}
    }
    env.update(COLUMNS="80", LC_ALL="C.UTF-8", PYTHONIOENCODING="utf-8", **environment)
    result = subprocess.run(
        [sys.executable, *program, *arguments],
        cwd=ROOT,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=TIMEOUT_SECONDS,
        check=False,
    )
    return {"exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def run_cli_concurrently(runs: Sequence[list[str]], **environment: str) -> list[dict[str, object]]:
    """Run independent CLI invocations at once; results keep the order of `runs`.

    Each run is still its own process, so the process boundary is tested as before. Only runs that
    share no state may be combined (help, validation, and refusal paths).
    """
    workers = min(len(runs), os.cpu_count() or 1) or 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda arguments: run_cli(arguments, **environment), runs))


def normalize_usage(output: str, prefix: str = "usage: ") -> str:
    """Ignore argparse synopsis wrapping while retaining the help body."""
    if not output.startswith(prefix):
        return output
    usage, separator, body = output.partition("\n\n")
    return re.sub(r"\n +", " ", usage) + separator + body
