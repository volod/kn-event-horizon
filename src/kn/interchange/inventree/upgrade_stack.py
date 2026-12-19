"""Start the candidate InvenTree stack for one vl-itree release."""

import logging
import re
import subprocess
from pathlib import Path

LOG = logging.getLogger(__name__)
RELEASE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
MAKE_TIMEOUT = 600
PREPARE = "inventree-candidate-prepare"
START = (
    "inventree-candidate-up",
    "inventree-candidate-access",
    "inventree-candidate-seed",
    "inventree-candidate-check",
)
ERROR_LINES = 12
TOKENISH = re.compile(r"(?i)(token|password|secret)\S*")


class StackError(RuntimeError):
    """The candidate stack could not be prepared, started, or seeded."""


def check_release(release: str) -> str:
    """A vl-itree tag, branch, or commit that make may receive."""
    if not RELEASE_REF.fullmatch(release):
        raise StackError("use a vl-itree tag, branch, or commit as --release")
    return release


def start_candidate(root: Path, release: str) -> None:
    """Prepare, start, give access, seed, and check the candidate stack."""
    check_release(release)
    _make(root, PREPARE, f"RELEASE={release}")
    for target in START:
        _make(root, target)


def _make(root: Path, target: str, *arguments: str) -> None:
    command = ["make", "--no-print-directory", target, *arguments]
    LOG.info("candidate stack: make %s", target)
    try:
        completed = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=MAKE_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise StackError(f"make {target} did not finish") from error
    if completed.returncode != 0:
        detail = _safe_tail(completed.stderr or completed.stdout)
        LOG.error("make %s failed", target)
        hint = f"make {target} failed; see docs/guide/inventree-upgrade.md"
        raise StackError(f"{hint}: {detail}" if detail else hint)


def _safe_tail(text: str) -> str:
    lines = [TOKENISH.sub("[redacted]", line.strip()) for line in text.splitlines() if line.strip()]
    return " | ".join(lines[-ERROR_LINES:])
