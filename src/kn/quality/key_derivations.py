"""Hold every hash that production code computes to one reviewed inventory.

Content keys come from kn-ontology. A producer that still derives a key as a SHA-256 is an explicit
transitional allowance with its intended kind, and every other hash states the role of its result.
The check reads the syntax tree, so it follows imports and aliases and never runs the code.
"""

import argparse
import ast
import json
import logging
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from kn.keys.forms import DIGEST_ROLES, KIND_ROLES
from kn.keys.registry import registry
from kn.quality.project_root import discover_project_root

INVENTORY: Final = Path("src/kn/contracts/resources/keys/derivations.json")
PACKAGE: Final = Path("src/kn")
# `label` is a hash that only names or spreads something: a lock number, a run, a file, an index or
# a value on a screen. No stored record refers to it as a key.
LABEL: Final = "label"
_ROLES: Final = KIND_ROLES | DIGEST_ROLES | {"archive_identity", LABEL}
_ALL: Final = frozenset({"*"})
# The functions that turn content into a digest or a name-based UUID, by the module that has them.
_SOURCES: Final[dict[str, frozenset[str]]] = {
    "hashlib": _ALL,
    "hmac": _ALL,
    "uuid": frozenset({"uuid3", "uuid5", "uuid8"}),
    "kn_ontology.keys": frozenset({"version_digest", "text_digest", "name_digest"}),
    "kn.review.model": frozenset({"digest"}),
    "kn.review.targets": frozenset({"content_version"}),
    "kn.interchange.ledger.keys": frozenset({"digest", "value_hash"}),
    "kn.semantic.verification": frozenset({"content_digest"}),
}
_HEX: Final = r"\[(?:0-9|a-f|A-F){2,3}\]"
_PARALLEL: Final = re.compile(rf"{_HEX}\{{(?:64|32)\}}|{_HEX}\{{9\}}8")
# Random run and generation names, which are neither digests nor keys.
_NAMES: Final = frozenset({"kn.archive.ledger_views", "kn.engine.packages.staging"})
_DIGEST_NAME: Final = re.compile(r"(?:^|_)(?:sha256|digest|hexdigest|hash)$")
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Allowance:
    role: str
    kinds: tuple[str, ...] = ()


type Inventory = dict[str, tuple[Allowance, ...]]


def problems(root: Path, inventory: Inventory) -> list[str]:
    """Every site that differs from its entry, and every pattern beside kn-ontology's.

    A function lists one entry for each hash in it, so a second hash needs a review of its own.
    """
    sites: Counter[str] = Counter()
    found: list[str] = []
    for path in sorted((root / PACKAGE).rglob("*.py")):
        module = _module(path.relative_to(root / "src"))
        tree = ast.parse(path.read_text(encoding="utf-8"))
        sites.update(f"{module}:{name}" for name in _sites(module, tree))
        found.extend(_pattern_problems(module, tree))
    return [*found, *_differences(sites, inventory), *_entry_problems(inventory)]


def _pattern_problems(module: str, tree: ast.Module) -> list[str]:
    if module in _NAMES or module.startswith("kn.keys"):
        return []
    return [f"{module}: use the digest and key patterns of kn.keys" for _ in _patterns(tree)]


def _differences(sites: Counter[str], inventory: Inventory) -> list[str]:
    counts = {
        site: (sites[site], len(inventory.get(site, ())))
        for site in sites.keys() | inventory.keys()
    }
    return [
        f"{site}: {hashes} hash(es), {entries} inventory entry(ies)"
        for site, (hashes, entries) in sorted(counts.items())
        if hashes != entries
    ]


def _entry_problems(inventory: Inventory) -> list[str]:
    known = {kind.label for kind in registry().kinds}
    return [
        f"{site}: {hint}"
        for site, items in sorted(inventory.items())
        for item in items
        if (hint := _refused(item, known))
    ]


def _refused(item: Allowance, known: set[str]) -> str | None:
    if item.role not in _ROLES:
        return "state a registered role"
    if (item.role in KIND_ROLES) != bool(item.kinds):
        return "name the intended kinds of a key, and of nothing else"
    return None if set(item.kinds) <= known else "name kinds of the KN key registry"


def read_inventory(path: Path) -> Inventory:
    data: dict[str, list[dict[str, Any]]] = json.loads(path.read_text(encoding="ascii"))
    return {
        site: tuple(Allowance(item["role"], tuple(item.get("kinds", ()))) for item in items)
        for site, items in data.items()
    }


def _module(path: Path) -> str:
    return ".".join(path.with_suffix("").parts).removesuffix(".__init__")


def _sites(module: str, tree: ast.Module) -> Iterator[str]:
    functions, modules = _bound(module, tree)
    for name, node in _scoped(tree, ()):
        if (
            (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in functions)
            or (
                isinstance(node, ast.Attribute)
                and _hashes(_resolved(ast.unparse(node.value), modules), node.attr)
            )
            or (isinstance(node, ast.Subscript) and _shortens(node))
        ):
            yield name or "<module>"


def _bound(module: str, tree: ast.Module) -> tuple[set[str], dict[str, str]]:
    """Local names of hash functions, and local names of the modules that have them."""
    functions = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and _hashes(module, node.name)
    }
    imported = _imported(tree)
    functions.update(local for local, source, name in imported if _hashes(source, name))
    modules = {local: f"{source}.{name}" for local, source, name in imported}
    return functions, {**modules, **_whole_modules(tree)}


def _resolved(text: str, modules: dict[str, str]) -> str:
    """The module that a dotted expression names, through the name that the import bound."""
    if text in modules:
        return modules[text]
    head, dot, rest = text.partition(".")
    return f"{modules.get(head, '')}{dot}{rest}"


def _imported(tree: ast.Module) -> list[tuple[str, str, str]]:
    """Local name, source module and original name of each `from` import."""
    return [
        (item.asname or item.name, node.module, item.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
        for item in node.names
    ]


def _whole_modules(tree: ast.Module) -> dict[str, str]:
    return {
        item.asname or item.name: item.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for item in node.names
    }


def _hashes(module: str, name: str) -> bool:
    known = _SOURCES.get(module, frozenset())
    return known is _ALL or name in known


def _shortens(node: ast.Subscript) -> bool:
    """A part of a digest names less than the digest does, so it needs its own review."""
    value = node.value.func if isinstance(node.value, ast.Call) else node.value
    if isinstance(value, ast.Subscript) and isinstance(value.slice, ast.Constant):
        name = str(value.slice.value)
    else:
        name = value.attr if isinstance(value, ast.Attribute) else getattr(value, "id", "")
    return isinstance(node.slice, ast.Slice) and bool(_DIGEST_NAME.search(name))


def _scoped(node: ast.AST, scope: tuple[str, ...]) -> Iterator[tuple[str, ast.AST]]:
    for child in ast.iter_child_nodes(node):
        inner = scope
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            inner = (*scope, child.name)
        yield ".".join(inner), child
        yield from _scoped(child, inner)


def _patterns(tree: ast.Module) -> Iterator[ast.Constant]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if _PARALLEL.search(text):
                yield node


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None)
    root = parser.parse_args().root or discover_project_root()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    found = problems(root, read_inventory(root / INVENTORY))
    for problem in found:
        _LOG.error("Key derivation: %s", problem)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
