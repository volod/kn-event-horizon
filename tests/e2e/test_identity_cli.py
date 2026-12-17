"""Real identity lookups and stable machine responses."""

import json
from pathlib import Path

from kn.identity.journal import Journal
from tests.e2e.support import FIXTURES, run_cli, run_cli_concurrently, write_json
from tests.identity.fixtures import A, C, F, history


def test_identity_lookup_goldens(tmp_path: Path, e2e_artifacts: Path) -> None:
    journal = Journal(tmp_path)
    for item in history():
        journal.append(item)

    expected = json.loads((FIXTURES / "identity-cli.json").read_text("ascii"))
    lookups = (("show", C), ("resolve", A), ("history", F))
    # Lookups only read the journal, so the nine runs go at once.
    runs = []
    for action, kn_id in lookups:
        arguments = ["identity", action, kn_id]
        runs += [arguments, [*arguments, "--json"], ["--json", *arguments]]
    results = iter(run_cli_concurrently(runs, DATA_DIR=str(tmp_path)))
    for action, _ in lookups:
        actual, machine, machine_first = next(results), next(results), next(results)
        write_json(e2e_artifacts / "cli" / "identity" / f"{action}.json", actual)
        assert actual == expected[action]
        assert machine["exit_code"] == 0
        assert machine == machine_first


def test_unknown_identity_does_not_create_a_journal(tmp_path: Path) -> None:
    actual = run_cli(["--json", "identity", "resolve", A], DATA_DIR=str(tmp_path))
    assert actual["exit_code"] == 1
    assert json.loads(str(actual["stderr"])) == {"error": {"code": "E_INPUT"}}
    assert list(tmp_path.iterdir()) == []
