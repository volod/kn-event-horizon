"""One source on two paths, an HTTP snapshot and a curated file, that expires and is read again."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.archive.model import deletion_scope
from kn.cli import main
from kn.engine.state import CHECKPOINTS, state_table
from kn.evidence.store import evidence_tables
from tests.engine.conftest import ProfileFile
from tests.engine.test_mapped_run import MASS
from tests.engine.test_snapshot import invoke, rows
from tests.sources.lifecycle_support import SOURCE

TABLES = (
    "claims",
    "claim_confirmations",
    "claim_evidence_status",
    "withdrawn_claims",
    "evidence_records",
    "canonical_facts",
    "review_items",
)
SCOPE = deletion_scope(SOURCE)
PURGE = {"purge_scopes": [SCOPE]}
ENDED = {"sources": {SOURCE: {"withdraw": True}}}


@dataclass
class Source:
    engine: sa.Engine
    root: Path
    caplog: pytest.LogCaptureFixture
    profile: ProfileFile
    # Makes the source state this mass in grams.
    state: Callable[[int], None]
    # Makes the source show one satellite for each mass. None is an empty listing, and a mass that is
    # no number quarantines its record.
    show: Callable[[Sequence[int | str]], None]
    runs: list[str] = field(default_factory=list)
    expiries: list[datetime] = field(default_factory=list)

    def run(self, mass: int | None = None) -> dict[str, Any]:
        if mass is not None:
            self.state(mass)
        result = invoke(self.profile, self.caplog)
        self.runs.append(result["run_id"])
        self.expiries.append(self._expiry(result["run_id"]))
        return result

    def sweep(self, *, until: int = 0, policy: dict[str, Any] | None = None) -> dict[str, Any]:
        """Withdraw what expired once the capture of this run did, counted from 1."""
        command = ["--json", "raw", "enforce-retention"]
        if policy is not None:
            path = self.root / "retention.json"
            path.write_text(json.dumps(policy), encoding="ascii")
            command += ["--policy", str(path)]
        if until:
            command += ["--at", self.expiries[until - 1].isoformat()]
        assert main(command) == 0
        return json.loads(self.caplog.messages[-1])

    def _expiry(self, run_id: str) -> datetime:
        found = [
            item.retention.expires_at
            for item in Archive.configured().iter_metadata()
            if item.batch.run_id == run_id and item.retention.expires_at is not None
        ]
        return max(found)

    def masses(self) -> list[tuple[str, str]]:
        """The current masses, each with the run whose capture states it."""
        facts, claims = evidence_tables()["canonical_facts"], evidence_tables()["claims"]
        keys = {
            row["claim_key"]
            for row in rows(self.engine, facts)
            if row["knowledge_to"] is None and row["field_id"] == MASS
        }
        return [
            (row["original_value"], self.run_of(row["evidence_id"]))
            for row in rows(self.engine, claims, "claim_key")
            if row["claim_key"] in keys
        ]

    def run_of(self, evidence_id: str) -> str:
        table = evidence_tables()["evidence_records"]
        (found,) = [row for row in rows(self.engine, table) if row["evidence_id"] == evidence_id]
        return Archive.configured().metadata(found["archive_record_id"]).batch.run_id

    def checkpoints(self) -> list[tuple[int, str]]:
        """Every revision with its content. A rebuild gives its runs other IDs."""
        found = rows(self.engine, state_table(CHECKPOINTS), "revision")
        return [(row["revision"], row["cursor_token"]) for row in found]

    def tables(self) -> dict[str, list[dict[str, Any]]]:
        found = {}
        for name in TABLES:
            table = evidence_tables()[name]
            order = [column.name for column in table.primary_key]
            found[name] = rows(self.engine, table, *order)
        return found

    def journal(self) -> bytes:
        (path,) = self.root.glob("identity/**/*.jsonl")
        return path.read_bytes()

    def rebuilds_give_the_same(self) -> None:
        live, journal = self.tables(), self.journal()
        for _ in range(2):
            assert main(["--json", "db", "rebuild"]) == 0
            rebuilt = self.tables()
            different = [name for name in TABLES if rebuilt[name] != live[name]]
            assert not different, different
            assert self.journal() == journal
