"""Trusted parser boundary: installed adapter code returns native records, never claims."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import cast

from kn.engine.mapping.model import NativeRecord
from kn.identity.profiles import Profile
from kn.review.model import digest
from kn.sources.config.schema import CrawlerConfigError

__all__ = ["Adapter", "NativeRecord", "Parser", "Snapshot", "engine_code_digests", "load_adapter"]


@dataclass(frozen=True, slots=True)
class Snapshot:
    """A parsed page. Records of other entity classes resolve through `profiles`."""

    schema_fingerprint: str
    identity_profile: Profile
    records: tuple[NativeRecord, ...]
    profiles: tuple[Profile, ...] = ()


type Parser = Callable[[bytes], Snapshot]


@dataclass(frozen=True, slots=True)
class Adapter:
    parse: Parser
    code_digest: str

    def count(self, body: bytes) -> int:
        return len(self.parse(body).records)


def engine_code_digests() -> dict[str, str]:
    root = Path(__file__).parent
    return {
        file.relative_to(root).as_posix(): sha256(file.read_bytes()).hexdigest()
        for file in sorted(root.rglob("*.py"))
    }


def load_adapter(entry_point: str) -> Adapter:
    """Resolve installed Python code by the namespace checked in crawler validation."""
    module_name, _, function = entry_point.partition(":")
    try:
        module = import_module(module_name)
        parser = getattr(module, function, None)
        if not callable(parser) or module.__file__ is None:
            raise ValueError("missing parser")
        source = Path(module.__file__)
        version = digest(
            {
                "entry_point": entry_point,
                "engine": engine_code_digests(),
                "parser": sha256(source.read_bytes()).hexdigest(),
            }
        )
    except (ImportError, OSError, ValueError):
        raise CrawlerConfigError(
            ("parse", "entry_point"), "parserUnavailable", "install the reviewed source adapter"
        ) from None
    return Adapter(cast(Parser, parser), version)
