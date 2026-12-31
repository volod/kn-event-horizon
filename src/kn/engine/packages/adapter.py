"""Installed package adapters validate payloads and supply a transactional projection."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any, Protocol

from pydantic import JsonValue
from sqlalchemy.engine import Connection

from kn.archive.model import Metadata
from kn.contracts.model import Contract
from kn.engine.adapter import engine_code_digests
from kn.review.model import digest
from kn.sources.config.schema import CrawlerConfigError

_ENTRY_POINT = re.compile(
    r"kn\.domains\.([a-z][a-z0-9_]*)(?:\.[A-Za-z_]\w*)+:[A-Za-z_]\w*", re.ASCII
)


@dataclass(frozen=True, slots=True)
class PackageLoad:
    """What a load adds to the result of its run, and the report that the engine stores for it."""

    details: dict[str, object] = field(default_factory=dict)
    report: dict[str, Any] | None = None
    # The contracts of the rows that it wrote under keys that an earlier capture can have had.
    restored: tuple[Contract, ...] = ()


class PackageProjection(Protocol):
    @property
    def origin_uri(self) -> str: ...

    @property
    def access(self) -> str: ...

    @property
    def record_count(self) -> int: ...

    def load(self, connection: Connection, capture: Metadata) -> PackageLoad:
        """Write database rows only. A withdrawal of the capture has to find each of them."""
        ...


@dataclass(frozen=True, slots=True)
class PackageAdapter:
    configure: Callable[[dict[str, Any]], dict[str, JsonValue]]
    prepare: Callable[[dict[str, bytes], str, dict[str, JsonValue]], PackageProjection]
    code_digest: Callable[[], str]


def resolve_adapter(entry_point: str, domain: str) -> PackageAdapter:
    match = _ENTRY_POINT.fullmatch(entry_point)
    if match is not None and match[1] == domain:
        module, _, name = entry_point.partition(":")
        try:
            adapter = getattr(import_module(module), name, None)
        except ImportError:
            adapter = None
        if isinstance(adapter, PackageAdapter):
            return adapter
    raise CrawlerConfigError(
        ("parse", "entry_point"), "parserUnavailable", "install the reviewed package adapter"
    )


def package_code_digest(entry_point: str, adapter: PackageAdapter) -> str:
    return digest((entry_point, engine_code_digests(), adapter.code_digest()))
