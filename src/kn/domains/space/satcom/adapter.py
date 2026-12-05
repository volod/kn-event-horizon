"""The SATCOM package adapter retains legacy keys and review targets."""

from hashlib import sha256
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.domains.space.satcom.importer import import_package
from kn.engine.packages.relational import csv_adapter
from kn.engine.packages.tabular import Package
from kn.review.model import digest


def _load_rows(connection: Connection, package: Package, contract: Contract) -> None:
    import_package(connection, package, contract)


def _code_digest() -> str:
    directory = Path(__file__).parent
    return digest(
        {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__), directory / "importer.py")
        }
    )


adapter = csv_adapter(
    "kn.space.satcom", _code_digest, fixed_source_id="space:satcom", load_rows=_load_rows
)
