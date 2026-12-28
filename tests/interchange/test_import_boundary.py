"""Only the package import, its command and its replay use the package import modules.

`IMPORT_ONLY` lists the tests that end together with the package import. No other test imports the
package import or one of these files, so every other check stays when the import is removed.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_IMPORT = re.compile(r"kn\.interchange\.(?:importer|import_\w+)(?=\.|$)")
CALLERS = frozenset({"kn.interchange.export.command", "kn.engine.replay"})
IMPORT_ONLY = frozenset(
    {
        "tests.engine.test_package_replay",
        "tests.engine.test_waiting_packages",
        "tests.integration.test_emptied_observations",
        "tests.integration.test_foreign_identities",
        "tests.integration.test_foreign_references",
        "tests.integration.test_import_locks",
        "tests.integration.test_import_producer",
        "tests.integration.test_import_validity",
        "tests.integration.test_interchange_import",
        "tests.integration.test_interchange_observation_export",
        "tests.integration.test_interchange_reorder",
        "tests.integration.test_own_packages",
        "tests.integration.test_package_corrections",
        "tests.integration.test_package_merges",
        "tests.integration.test_package_reviews",
        "tests.integration.test_package_subjects",
        "tests.integration.test_reexported_merges",
        "tests.integration.test_refused_load",
        "tests.integration.test_shared_identifiers",
        "tests.interchange.test_disconnected_import",
        "tests.interchange.test_foreign_references",
        "tests.interchange.test_import_claim_references",
        "tests.interchange.test_import_emptied_fields",
        "tests.interchange.test_import_instants",
        "tests.interchange.test_import_issuers",
        "tests.interchange.test_import_members",
        "tests.interchange.test_import_merge_proofs",
        "tests.interchange.test_import_order",
        "tests.interchange.test_import_validity",
        "tests.interchange.test_package_import",
        "tests.interchange.test_package_merges",
    }
)


def _module(path: Path, base: Path) -> str:
    return ".".join(path.relative_to(base).with_suffix("").parts).removesuffix(".__init__")


def _references(source: str, package: str) -> Iterator[str]:
    """Every module or member that the code imports, and every dotted name in a string."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            parents = package.split(".")
            start = parents[: len(parents) - node.level + 1] if node.level else []
            module = ".".join([*start, *([node.module] if node.module else [])])
            yield from (f"{module}.{item.name}" for item in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def _uses_import(source: str, package: str = "") -> bool:
    return any(PACKAGE_IMPORT.match(name) for name in _references(source, package))


def _sources(base: Path, root: Path) -> dict[str, tuple[str, str]]:
    """The text and the package of each module."""
    found = {}
    for path in root.rglob("*.py"):
        name = _module(path, base)
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        found[name] = path.read_text(encoding="utf-8"), package
    return found


@pytest.mark.parametrize(
    "source",
    [
        "from kn.interchange.import_read import open_package",
        "from kn.interchange import importer",
        "from kn.interchange import errors, import_model as model",
        "import kn.interchange.importer as x",
        "def late():\n    from kn.interchange.importer import import_package",
        "from .importer import import_package",
        "from . import import_order",
        "patch('kn.interchange.importer.load')",
    ],
)
def test_each_form_of_an_import_is_found(source: str) -> None:
    assert _uses_import(source, "kn.interchange")


def test_other_modules_with_such_a_name_are_not_the_package_import() -> None:
    source = "from kn.books.importer import run\nfrom kn.interchange.inventree import imports\n"
    assert not _uses_import(source + '"Read kn.interchange.importer first."\n')


def test_only_the_import_its_command_and_its_replay_use_the_package_import() -> None:
    using = {
        name
        for name, (source, package) in _sources(ROOT / "src", ROOT / "src/kn").items()
        if _uses_import(source, package) and PACKAGE_IMPORT.match(name) is None
    }
    assert using == CALLERS


def test_only_the_tests_of_the_import_depend_on_it() -> None:
    sources = _sources(ROOT, ROOT / "tests")
    own = _module(Path(__file__), ROOT)
    using = {
        name
        for name, (source, package) in sources.items()
        if name != own
        and (
            _uses_import(source, package)
            or any(
                item in IMPORT_ONLY or item.rpartition(".")[0] in IMPORT_ONLY
                for item in _references(source, package)
            )
        )
    }
    assert using == IMPORT_ONLY
