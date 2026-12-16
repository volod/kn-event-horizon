"""Replay exchange journals into the interchange schema during a development rebuild."""

import logging
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.db.platform import role_name
from kn.db.statements import ResetRole, SetRole
from kn.interchange.ledger import apply, project
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import exchange_journals

logger = logging.getLogger(__name__)


def replay_exchange(connection: Connection, data_dir: Path, catalog: InterchangeContract) -> int:
    """Insert the folded journals in the caller's transaction. Return how many rows were new."""
    if not connection.in_transaction():
        raise ValueError("exchange replay requires a caller-owned transaction")
    added = 0
    for journal in exchange_journals(data_dir):
        batch = project(fold(journal.read()), catalog)
        if not any(batch.values()):
            continue
        connection.execute(SetRole(role_name("interchange", "loader")))
        try:
            new = apply(connection, batch)
        finally:
            connection.execute(ResetRole())
        added += new
        logger.info(
            "replayed exchange ledger counterpart=%s new=%s",
            journal.counterpart_id,
            new,
        )
    return added
