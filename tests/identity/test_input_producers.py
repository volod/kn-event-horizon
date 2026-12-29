"""Each input of the identity path has a production caller, so no rule runs only in tests."""

import ast
from collections.abc import Iterator
from dataclasses import fields, is_dataclass
from functools import cache
from pathlib import Path

import pytest
from pydantic import BaseModel

import kn
from kn.engine.mapping.model import MappedRecord
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import Link, Merge, Reclassify, Retire, Split, Unlink, Version
from kn.identity.tracking.delivery import Delivery, SetStatement

INPUTS = (
    *(Key, Observation, Reading, MappedRecord, Delivery, SetStatement),
    *(Link, Merge, Reclassify, Retire, Split, Unlink, Version),
)


@cache
def _modules() -> tuple[tuple[frozenset[tuple[str, str]], tuple[ast.Call, ...]], ...]:
    """What each production module imports or defines, with its calls."""
    found = []
    root = Path(kn.__file__).parent
    for path in root.rglob("*.py"):
        own = ".".join(("kn", *path.relative_to(root).with_suffix("").parts))
        nodes = list(ast.walk(ast.parse(path.read_text())))
        known = {
            (node.module or "", item.name)
            for node in nodes
            if isinstance(node, ast.ImportFrom)
            for item in node.names
        }
        known |= {(own, node.name) for node in nodes if isinstance(node, ast.ClassDef)}
        found.append((frozenset(known), tuple(n for n in nodes if isinstance(n, ast.Call))))
    return tuple(found)


def _names(model: type) -> list[str]:
    if is_dataclass(model):
        return [item.name for item in fields(model)]
    assert issubclass(model, BaseModel)
    return [name for name in model.model_fields if name != "kind"]


def _given(model: type) -> Iterator[str]:
    """The inputs that a call of the model gives, or a copy that replaces some of them."""
    for known, calls in _modules():
        if (model.__module__, model.__name__) in known:
            for call in calls:
                yield from _stated(call, model)


def _stated(call: ast.Call, model: type) -> Iterator[str]:
    match call.func:
        case ast.Name(id=name) if name == model.__name__:
            yield from _names(model)[: len(call.args)]
            yield from (item.arg for item in call.keywords if item.arg is not None)
        case ast.Attribute(attr="model_copy"):
            for item in call.keywords:
                if isinstance(item.value, ast.Dict):
                    yield from (str(ast.literal_eval(key)) for key in item.value.keys if key)


@pytest.mark.parametrize("model", INPUTS, ids=lambda model: model.__name__)
def test_production_code_gives_each_input(model: type) -> None:
    given = set(_given(model))
    assert [name for name in _names(model) if name not in given] == []
