"""Internal operator queue over deterministic evidence and identity review keys."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.lineage import jsonable, withdrawn_view
from kn.evidence.store import evidence_tables
from kn.evidence.vocabulary import FACT_REVIEW_KINDS
from kn.evidence.withdrawn import shown_withdrawals
from kn.identity.events import Event
from kn.identity.journal import Journal as IdentityJournal
from kn.identity.model import Match
from kn.identity.state import State
from kn.interchange.sync.reviews import shown_conflicts
from kn.keys.registry import derive
from kn.keys.typed import CLAIM_FORM, EXCHANGE_CANDIDATE_FORM
from kn.review.model import Decision, ItemRecord, KeyPart, Target, digest
from kn.review.protocol import project
from kn.review.queue_model import KINDS, Choice
from kn.review.targets import ContractResolver

EVIDENCE = "kn.core.evidence"
IDENTITY = "kn.core.identity"
# The detail that names the withdrawn candidates of an item.
WITHDRAWN = "withdrawn"


@dataclass(frozen=True)
class Item:
    item_id: str
    kind: str
    candidates: tuple[str, ...]
    target: Target
    details: Mapping[str, Any]
    record: ItemRecord | None = None

    def choice(self, selected: str | None) -> Choice:
        return Choice(
            item_id=self.item_id,
            kind=self.kind,
            candidates=self.candidates,
            selected=selected,
            record=self.record,
        )

    def document(self, events: tuple[Decision, ...]) -> dict[str, object]:
        result = project([e for e in events if e.target == self.target], self.target)
        return {
            "item_id": self.item_id,
            "kind": self.kind,
            "candidates": list(self.candidates),
            "target": self.target.model_dump(mode="json"),
            "details": dict(self.details),
            "state": "open" if result.state == "unreviewed" else result.state,
            "heads": list(result.heads),
            **result.stamp.model_dump(mode="json"),
        }


def items(
    connection: Connection,
    resolver: ContractResolver,
    identity: IdentityJournal,
    tables: Mapping[str, sa.Table] | None = None,
    state: State | None = None,
) -> dict[str, Item]:
    result = _evidence_items(connection, resolver, identity, tables or evidence_tables())
    state = state if state is not None else identity.state()
    for event in state.events:
        if isinstance(match := event.payload, Match) and match.decision == "review":
            item = identity_item(event)
            result[item.item_id] = item
    return dict(sorted(result.items()))


def _evidence_items(
    connection: Connection,
    resolver: ContractResolver,
    identity: IdentityJournal,
    tables: Mapping[str, sa.Table],
) -> dict[str, Item]:
    dataset = resolver.dataset(EVIDENCE, "review_items")
    rows = connection.execute(sa.select(tables["review_items"])).mappings().all()
    offered = {row["item_id"]: tuple(json.loads(row["candidates_json"])) for row in rows}
    conflicts = _conflicts(offered.values(), identity.data_dir)
    result = {}
    for row in rows:
        if row["kind"] not in KINDS:
            raise ValueError("unregistered review kind")
        key = row["item_id"]
        candidates = offered[key]
        facts = row["kind"] in FACT_REVIEW_KINDS
        details: dict[str, object] = {
            "kn_id": row["kn_id"],
            "field_id": row["field_id"],
            "reason": row["reason_code"],
            "claims": _reviewed_claims(connection, tables["claims"], candidates) if facts else [],
        }
        if facts and (gone := _withdrawn_candidates(connection, tables, candidates)):
            details[WITHDRAWN] = gone
        if shown := [conflicts[item] for item in candidates if item in conflicts]:
            details["exchange"] = shown
        result[key] = Item(
            key,
            row["kind"],
            candidates,
            dataset.target(dict(row), "workflow"),
            details,
            ItemRecord(**{name: row[name] for name in ItemRecord.model_fields}) if facts else None,
        )
    return result


def documents(found: Iterable[Item], events: tuple[Decision, ...]) -> list[dict[str, object]]:
    """The items as the queue shows them, without one that an earlier item answers.

    An identity change gives the claims of an object to another one, and the same claims then open an
    item of the new object. The decision about them holds, so nobody is asked again.
    """
    shown = [(item, item.document(events)) for item in found]
    answered = {
        (item.kind, item.candidates)
        for item, document in shown
        if item.record is not None and document["state"] != "open"
    }
    return [
        document
        for item, document in shown
        if document["state"] != "open"
        or item.record is None
        or (item.kind, item.candidates) not in answered
    ]


def _conflicts(offered: Iterable[tuple[str, ...]], data_dir: Path) -> dict[str, dict[str, object]]:
    """The exchange conflicts by candidate. The journals are read only when an item offers one."""
    if any(EXCHANGE_CANDIDATE_FORM.accepts(key) for keys in offered for key in keys):
        return shown_conflicts(data_dir)
    return {}


def _reviewed_claims(
    connection: Connection, claims: sa.Table, candidates: tuple[str, ...]
) -> list[dict[str, object]]:
    query = (
        sa.select(claims)
        .where(claims.c.claim_key.in_(_claim_keys(candidates)))
        .order_by(claims.c.claim_key)
    )
    return [jsonable(dict(claim)) for claim in connection.execute(query).mappings()]


def _withdrawn_candidates(
    connection: Connection, tables: Mapping[str, sa.Table], candidates: tuple[str, ...]
) -> list[dict[str, Any]]:
    """The candidates whose capture was withdrawn after a person answered the item."""
    rows = shown_withdrawals(connection, tables, _claim_keys(candidates))
    return [withdrawn_view(row) for row in rows]


def identity_item(event: Event) -> Item:
    match = event.payload
    assert isinstance(match, Match)
    kind = "identity_drift" if match.trace.route == "conflict" else "identity_match"
    candidates = tuple(sorted(candidate.kn_id for candidate in match.candidates))
    # A no-candidate quarantine is still reviewable as an accept/reject workflow item.
    choices = candidates or (event.event_id,)
    return Item(
        derive("idreview", {"item_kind": kind, "match": event.event_id}).text,
        kind,
        choices,
        Target(
            contract_id=IDENTITY,
            dataset="matches",
            key=(
                KeyPart(field_id="identity.matches.match_id", kind="string", value=event.event_id),
            ),
            scope="record",
            version=digest(match.model_dump(mode="json")),
            purpose="workflow",
        ),
        {
            "match_id": event.event_id,
            "record": match.record.model_dump(mode="json"),
            "profile_digest": match.profile_digest,
            "profile_version": match.profile_version,
            "candidates": [candidate.model_dump(mode="json") for candidate in match.candidates],
        },
    )


def _claim_keys(candidates: tuple[str, ...]) -> list[str]:
    """The claims among the candidates. An exchange candidate is in `details["exchange"]`."""
    return [key for key in candidates if CLAIM_FORM.accepts(key)]


def validate_item(connection: Connection, resolver: ContractResolver, item: Item) -> None:
    if item.kind.startswith("identity_"):
        return
    resolver.resolve(connection, item.target)
    if item.kind in FACT_REVIEW_KINDS:
        claims = resolver.dataset(EVIDENCE, "claims").table
        found: set[str] = set(
            connection.scalars(
                sa.select(claims.c.claim_key).where(
                    claims.c.claim_key.in_(_claim_keys(item.candidates))
                )
            )
        )
        found |= {conflict["candidate"] for conflict in item.details.get("exchange", ())}
        found |= {row["claim_key"] for row in item.details.get(WITHDRAWN, ())}
        if found != set(item.candidates):
            raise ValueError("review item has orphaned claim candidates")
