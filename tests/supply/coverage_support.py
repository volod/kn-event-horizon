"""Shared access to the checked-in coverage matrix for the supply tests."""

import copy
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from kn.supply.coverage import COVERAGE_PATH, load
from kn.supply.coverage_model import Coverage

ROOT = Path(__file__).resolve().parents[2]


@cache
def _raw() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load((ROOT / COVERAGE_PATH).read_text(encoding="ascii"))
    return document


def raw() -> dict[str, Any]:
    """A deep copy that a test can mutate."""
    return copy.deepcopy(_raw())


@cache
def matrix() -> Coverage:
    return load(ROOT / COVERAGE_PATH)
