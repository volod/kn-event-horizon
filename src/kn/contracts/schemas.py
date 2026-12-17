"""Offline schema pins and the shared KN extension registry."""

import copy
import hashlib
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft201909Validator, FormatChecker

from kn.contracts.diagnostics import ContractError

RESOURCES = Path(__file__).parent / "resources"
PLATFORM = RESOURCES / "platform.json"
SCHEMA_FILES = ("odcs-3.1.0.json", "kn-extensions.json")


@dataclass(frozen=True, eq=False)
class PinnedValidators:
    """Compiled validators of the pinned schemas. Shared between calls: never mutate `registry`.

    One instance exists per verified schema content, so it compares and hashes by identity.
    """

    odcs: Draft201909Validator
    registry: dict[str, Any]
    extensions: Draft201909Validator


def platform_policy() -> dict[str, Any]:
    """The KN schemas and role kinds: the only places a storage contract can deploy to."""
    return dict(json.loads(PLATFORM.read_text(encoding="ascii")))


def _pinned_contents() -> tuple[bytes, bytes]:
    """Read both mandatory schemas and verify their pins, on every call."""
    pins = json.loads((RESOURCES / "pins.json").read_text(encoding="ascii"))
    contents: list[bytes] = []
    for name in SCHEMA_FILES:
        content = (RESOURCES / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != pins.get(name):
            raise ContractError((), "checksum", f"restore the pinned schema: {name}")
        contents.append(content)
    return contents[0], contents[1]


# Parsing and checking a schema, and compiling its validator, is the expensive part. The caches are
# keyed by the verified content, so a changed schema is parsed and checked again.
@cache
def _checked_schema(content: bytes) -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(content)
    Draft201909Validator.check_schema(schema)
    return schema


@cache
def _validators(odcs: bytes, registry: bytes) -> PinnedValidators:
    extensions = _checked_schema(registry)
    return PinnedValidators(
        odcs=Draft201909Validator(_checked_schema(odcs), format_checker=FormatChecker()),
        registry=extensions,
        extensions=Draft201909Validator(extensions, format_checker=FormatChecker()),
    )


def pinned_schemas() -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify both mandatory schema pins even when a document uses no extensions."""
    odcs, registry = _pinned_contents()
    return copy.deepcopy(_checked_schema(odcs)), copy.deepcopy(_checked_schema(registry))


def pinned_validators() -> PinnedValidators:
    """The validators of both pinned schemas; the pins are verified on every call."""
    return _validators(*_pinned_contents())
