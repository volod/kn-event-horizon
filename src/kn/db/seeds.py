"""Explicit reviewed seed registry; proposals and source packages are never discovered here."""

from collections.abc import Callable

from sqlalchemy.engine import Connection

from kn.db.platform import SCHEMAS, role_name
from kn.db.statements import ResetRole, SetRole
from kn.semantic.seed_loader import load_reviewed_seeds as load_semantic_seeds
from kn.sources.catalogue import load_reviewed_catalogue

# Explicit registry: no proposal discovery at rebuild time.
SOURCE_CATALOGUE_LOADER = ("system", load_reviewed_catalogue)
REVIEWED_SEED_LOADERS: tuple[tuple[str, Callable[[Connection], None]], ...] = (
    SOURCE_CATALOGUE_LOADER,
    ("semantic", load_semantic_seeds),
)


def _as_loader(connection: Connection, schema: str, loader: Callable[[Connection], None]) -> None:
    if schema not in SCHEMAS:
        raise ValueError("reviewed seeds must target a KN schema")
    connection.execute(SetRole(role_name(schema, "loader")))
    loader(connection)
    connection.execute(ResetRole())


def apply_source_catalogue(connection: Connection) -> None:
    """Apply reviewed source inputs on upgrade, including when Alembic is already at head."""
    _as_loader(connection, *SOURCE_CATALOGUE_LOADER)


def load_reviewed_seeds(connection: Connection) -> None:
    """Load reviewed content in the rebuild transaction with DML privileges only."""
    for schema, loader in REVIEWED_SEED_LOADERS:
        _as_loader(connection, schema, loader)
