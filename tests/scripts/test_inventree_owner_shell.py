"""vl-itree 2.1+ in the access helpers: commands in the server run as the data owner, and access
verifies the API and the web UI before it creates the account. An earlier release keeps both off.
"""

import subprocess
from pathlib import Path

from tests.scripts.inventree_shell_support import (
    DEFAULTS,
    GIT,
    RELEASE_TAG,
    calls,
    checkout,
    commit,
    pin,
    run,
)


def _dev(tmp_path: Path, defaults: str = DEFAULTS, verify: bool = True) -> Path:
    """The prepared development stack of a release with DEFAULTS, and an empty call log."""
    repo = checkout(tmp_path / "remote", defaults=defaults)
    if not verify:
        (repo / "scripts" / "lib" / "verify.sh").unlink()
        commit(repo, "a release before verify")
        subprocess.run([*GIT, "-C", str(repo), "tag", "-f", RELEASE_TAG], capture_output=True)
    prepared = run(tmp_path, "kn_inventree_stack_prepare DEV", **pin(repo))
    assert prepared.returncode == 0, prepared.stderr
    (tmp_path / "calls.log").write_text("")
    return tmp_path / "data" / "inventree-dev" / "vl-itree"


ACCESS = "kn_inventree_stack_access DEV"


def test_a_failed_verify_stops_before_the_account(tmp_path: Path) -> None:
    _dev(tmp_path)
    result = run(tmp_path, ACCESS, KN_TEST_VERIFY_STATUS="1")

    assert result.returncode == 1
    assert "failed vl-itree's verify" in result.stderr
    assert not [line for line in calls(tmp_path) if line.startswith(("docker|", "curl|"))]
    assert not (tmp_path / "data" / "inventree-dev" / "secrets" / "token").exists()
