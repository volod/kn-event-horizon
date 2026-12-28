"""KN has no package import: no module of it, and no other code that loads a package."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_READER = "kn.interchange.package_files"
# Validation and the check of an export. They store nothing.
READER = "src/kn/interchange/export/package.py"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {
        item.name for node in ast.walk(tree) if isinstance(node, ast.Import) for item in node.names
    }
    return names | {str(node.module) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}


def test_no_module_of_the_package_import_exists() -> None:
    package = ROOT / "src/kn/interchange"
    assert package.is_dir()
    assert not [*package.glob("import*.py"), *package.glob("import*/")]


def test_only_validation_and_the_export_read_a_package() -> None:
    using = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src/kn").rglob("*.py")
        if PACKAGE_READER in _imports(path)
    }
    assert using == {READER}
