"""Passing the available subset cannot clear unimplemented release operator paths."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.e2e.support import ROOT, TIMEOUT_SECONDS
from tests.garbage_guard import nested_session_environment


@pytest.mark.parametrize("write_artifacts", [False, True])
def test_release_gate_rejects_a_passing_subset(tmp_path: Path, write_artifacts: bool) -> None:
    arguments = [
        sys.executable,
        "-m",
        "pytest",
        "tests/e2e/test_data.py",
        "tests/i18n/test_core.py",
        "-k",
        "missing_data_translation or original_in_requested_language",
        "-p",
        "no:cacheprovider",
        "--require-bilingual-release",
    ]
    if write_artifacts:
        arguments.extend(["--e2e-artifacts", str(tmp_path)])
    with nested_session_environment() as nested_tmp:
        result = subprocess.run(
            arguments,
            cwd=ROOT,
            env={**os.environ, **nested_tmp},
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "2 passed" in result.stdout
    if write_artifacts:
        report = json.loads((tmp_path / "manifest.json").read_text("ascii"))
        assert report["test_exit_code"] == 0
        assert (
            report["selected_tests"]
            == report["passed_tests"]
            == [
                "tests/e2e/test_data.py::test_missing_data_translation_preserves_original_language",
                "tests/i18n/test_core.py::test_original_in_requested_language_precedes_english_translation",
            ]
        )
        assert report["release_ready"] is False
        assert report["release_blockers"] == {
            "space_dashboards_and_map": "space-dashboard-bundles",
            "gdelt_dashboards": "gdelt-watch-dashboard",
            "microelectronics_dashboards": "microelectronics-comparison-dashboards",
            "browser_screenshots": "dashboards-as-code",
            "dates_units_and_missing_value_labels": "dashboards-as-code",
        }
