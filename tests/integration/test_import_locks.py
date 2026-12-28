"""A rebuild that starts during a package import waits for it, and both finish."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection, Engine

from kn.interchange import importer
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.integration.test_interchange_import import _organization, _sealed
from tests.integration.test_rebuild_locks import Start, rebuild_beside
from tests.interchange.builders import ORG
from tests.interchange.supply_package import PRODUCER


def _package(data: Path) -> Path:
    path = data / "package.zip"
    path.write_bytes(_sealed(load(discover_project_root()), _organization(ORG, "Alpha")))
    return path


def _package_import(connection: Connection, data: Path, start: Start) -> None:
    path = _package(data)
    plan = importer.plan_import
    imports: list[None] = []

    def plan_during_rebuild(*args: Any, **options: Any) -> Any:
        imports.append(None)
        if len(imports) == 1:  # The rebuild replays the package and plans it again.
            start()
        return plan(*args, **options)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(importer, "plan_import", plan_during_rebuild)
        importer.import_package(path, data, connection=connection, producer=PRODUCER)


def test_a_rebuild_waits_for_a_running_package_import(
    committed_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rebuild_beside(committed_engine, tmp_path, monkeypatch, _package_import)
