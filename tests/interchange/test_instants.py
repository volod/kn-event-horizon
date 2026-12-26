"""An instant whose UTC value is outside the calendar is a named problem, never a traceback."""

import copy
import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from kn.contracts.field_exports import TIMESTAMP_PATTERN
from kn.evidence.ranking import Audience
from kn.interchange import InterchangeError, load, validate
from kn.interchange.export.model import Snapshot
from kn.interchange.export.select import select
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.importer import import_package
from kn.interchange.inventree.imports.pages import updated_at
from kn.interchange.ledger.validate import problems
from kn.interchange.values import instant_problems, validity_problems
from tests.instants import LIMITS, OUTSIDE
from tests.interchange.builders import FETCHED, examples
from tests.interchange.ledger_fixture import representative
from tests.interchange.supply_package import PRODUCER

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = load(ROOT)
DOCUMENTS = examples(CONTRACT)
_TIMESTAMP = re.compile(TIMESTAMP_PATTERN)
# The contract declares the manifest watermark as text, so a producer may state another token.
_TEXT = ("watermark",)


def _places(node: Any, path: tuple[str | int, ...] = ()) -> Iterator[tuple[str | int, ...]]:
    """Every place of a document that states a timestamp."""
    if isinstance(node, dict):
        for name, value in node.items():
            yield from _places(value, (*path, name))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _places(value, (*path, index))
    elif isinstance(node, str) and _TIMESTAMP.fullmatch(node) and path != _TEXT:
        yield path


def _with(document: dict[str, Any], path: tuple[str | int, ...], value: str) -> dict[str, Any]:
    changed = copy.deepcopy(document)
    node: Any = changed
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    return changed


@pytest.mark.parametrize("value", OUTSIDE)
@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_every_timestamp_of_a_package_document_is_checked(name: str, value: str) -> None:
    schema, document = DOCUMENTS[name]
    for path in _places(document):
        with pytest.raises(InterchangeError) as caught:
            validate(_with(document, path, value), schema, CONTRACT)
        assert path in {item.location for item in caught.value.diagnostics}
        assert value not in str(caught.value)


def test_the_fixtures_state_every_kind_of_timestamp() -> None:
    found = {path[-1] for _schema, body in DOCUMENTS.values() for path in _places(body)}
    assert found == {"as_of", "fetched_at", "human_verified_at", "valid_from", "value"}


@pytest.mark.parametrize("value", OUTSIDE)
def test_the_end_of_a_validity_interval_is_checked(value: str) -> None:
    path = ("fields", 1, "validity")
    found = validity_problems({"valid_from": FETCHED, "valid_to": value}, path)
    assert [item.location for item in found] == [(*path, "valid_to")]


@pytest.mark.parametrize("value", LIMITS)
def test_the_first_and_last_instants_have_no_problem(value: str) -> None:
    assert instant_problems(value, ("fetched_at",)) == []
    assert select(Snapshot(as_of=FETCHED), CONTRACT, Audience(), watermark=value).documents == ()


@pytest.mark.parametrize("value", OUTSIDE)
def test_an_export_watermark_outside_the_calendar_is_refused(value: str) -> None:
    with pytest.raises(InterchangeError) as caught:
        select(Snapshot(as_of=FETCHED), CONTRACT, Audience(), watermark=value)
    assert [(item.location, item.rule) for item in caught.value.diagnostics] == [
        (("watermark",), "manifest")
    ]


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_package_outside_the_calendar_is_refused_before_the_archive(
    value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    record = DOCUMENTS["object-manufacturer-part.json"][1]
    place = next(path for path in _places(record) if path[-1] == "fetched_at")
    path = tmp_path / "package.zip"
    path.write_bytes(_sealed(record))
    assert open_package(path.read_bytes(), CONTRACT).records
    path.write_bytes(_sealed(_with(record, place, value)))
    with pytest.raises(InterchangeError, match="explicit offset"):
        import_package(path, tmp_path / "data")
    assert [item.name for item in tmp_path.iterdir()] == ["package.zip"]


def _sealed(record: dict[str, Any]) -> bytes:
    return seal_package([record], CONTRACT, producer=PRODUCER, as_of=FETCHED)


@pytest.mark.parametrize("value", OUTSIDE)
def test_an_exchange_ledger_row_outside_the_calendar_is_a_problem(value: str) -> None:
    rows = representative(CONTRACT)
    assert problems(rows, CONTRACT) == []
    first = replace(rows.bindings[0], bound_at=datetime.fromisoformat(value))
    found = problems(replace(rows, bindings=(first, *rows.bindings[1:])), CONTRACT)
    assert "bound_at" in {item.location[-1] for item in found}


@pytest.mark.parametrize("value", OUTSIDE)
def test_an_inventree_time_outside_the_calendar_is_unreadable(value: str) -> None:
    assert updated_at(value) is None
