"""An installed command must not need a package that only the `dev` extra installs."""

import subprocess
import sys
from importlib.metadata import distribution, packages_distributions

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from kn.metadata import DISTRIBUTION_NAME

_IMPORT_WITHOUT = """
import importlib, sys
module, *hidden = sys.argv[1:]
sys.modules.update(dict.fromkeys(hidden))
importlib.import_module(module)
"""
"""Imports a module as if the hidden packages were not installed."""
_COMMANDS = {entry.name: entry.module for entry in distribution(DISTRIBUTION_NAME).entry_points}


def _runtime_distributions() -> set[str]:
    """Return the project and everything that installs with it when no extra is named."""
    found: set[tuple[str, str]] = set()
    pending = [(canonicalize_name(DISTRIBUTION_NAME), "")]
    while pending:
        name, extra = pending.pop()
        if (name, extra) in found:
            continue
        found.add((name, extra))
        for text in distribution(name).requires or ():
            required = Requirement(text)
            if required.marker is None or required.marker.evaluate({"extra": extra}):
                pending += [
                    (canonicalize_name(required.name), wanted) for wanted in ("", *required.extras)
                ]
    return {name for name, _ in found}


@pytest.mark.parametrize("module", _COMMANDS.values(), ids=_COMMANDS.keys())
def test_a_command_starts_without_the_development_packages(module: str) -> None:
    runtime = _runtime_distributions()
    hidden = [
        name
        for name, owners in packages_distributions().items()
        if runtime.isdisjoint(map(canonicalize_name, owners))
    ]

    completed = subprocess.run(
        [sys.executable, "-c", _IMPORT_WITHOUT, module, *hidden],
        capture_output=True,
        text=True,
        check=False,
    )

    assert "pytest" in hidden
    assert completed.returncode == 0, completed.stderr
