"""Run every key scheme or arrival order of one rule in one test, and name each case that fails."""

import inspect
from collections.abc import Callable, Iterable
from functools import wraps
from pathlib import Path
from typing import Any

import pytest


def _failure(test: Callable[..., None], given: dict[str, Any], case: dict[str, Any]) -> str | None:
    """What an assertion of this case says. Any other error stops the test and names the case."""
    try:
        test(**given, **case)
    except (AssertionError, pytest.fail.Exception) as error:
        return f"{case}: {error}"
    except Exception as error:
        error.add_note(f"case {case}")
        raise
    return None


def _own_directory(fixtures: dict[str, Any], number: int) -> dict[str, Any]:
    if not isinstance(root := fixtures.get("tmp_path"), Path):
        return fixtures
    directory = root / f"case-{number}"
    directory.mkdir()
    return {**fixtures, "tmp_path": directory}


def every_case(
    names: str | tuple[str, ...], values: Iterable[Any]
) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Like `parametrize`, but the cases are one test. Each case gets its own `tmp_path`."""
    keys = (names,) if isinstance(names, str) else names
    rows = ((value,) for value in values) if isinstance(names, str) else values
    cases = [dict(zip(keys, row, strict=True)) for row in rows]
    assert cases, "a rule without a case checks nothing"

    def decorate(test: Callable[..., None]) -> Callable[..., None]:
        @wraps(test)
        def run(**fixtures: Any) -> None:
            found = (
                _failure(test, _own_directory(fixtures, number), case)
                for number, case in enumerate(cases)
            )
            if failed := [item for item in found if item is not None]:
                pytest.fail(f"{len(failed)} of {len(cases)} cases\n" + "\n".join(failed[:5]))

        signature = inspect.signature(test)
        kept = [item for name, item in signature.parameters.items() if name not in keys]
        run.__signature__ = signature.replace(parameters=kept)  # type: ignore[attr-defined]
        return run

    return decorate
