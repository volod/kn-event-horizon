"""Keep the entity tags of each object equal to the classifications that its source records state.

A tag is one concept that one source record states for the object, with the evidence and the validity
of the claim. The claims of every classification field give them, so a merge, a split, a withdrawal
and a rebuild need no rule of their own. An import that knows a classification from elsewhere writes
its tags itself, such as the native tags of InvenTree. Those only follow their object here.
"""

import json
import logging
from collections.abc import Collection, Iterable, Iterator, Mapping
from datetime import datetime
from functools import cache
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.sqlalchemy import metadata
from kn.domains.space.store import replace_rows
from kn.evidence.model import Claim
from kn.evidence.read import lookup, related_claims
from kn.evidence.supersession import replaced_from
from kn.evidence.values import ConceptValue, Missing
from kn.evidence.withdrawn import withdrawals
from kn.identity.claim_placement import claim_owner, record_owner
from kn.identity.state import State
from kn.review.fact_scope import family
from kn.semantic.classification import (
    PREFIX,
    classification_field,
    classified_scheme,
    tag_table,
)
from kn.semantic.structure import semantic_contract

_LOG = logging.getLogger(__name__)
# The method of a tag that a claim of a classification field gives.
STATED = "stated by the source"
UNREVIEWED = "unreviewed"

type Row = dict[str, Any]
type Tables = Mapping[str, sa.Table]
type Interval = tuple[datetime | None, datetime | None]


@cache
def _concepts() -> sa.Table:
    return metadata(semantic_contract()).tables["semantic.concepts"]


def classification_fields(connection: Connection, fields: Collection[str] | None) -> set[str]:
    """The classification fields among these, or all. Each one names a stored scheme."""
    if fields is not None and not any(map(classified_scheme, fields)):
        return set()
    schemes = metadata(semantic_contract()).tables["semantic.concept_schemes"]
    rows = connection.execute(sa.select(schemes.c.id))
    stored = {classification_field(str(row.id)) for row in rows}
    return stored if fields is None else stored & set(fields)


def project_tags(
    connection: Connection, state: State, evidence: Tables, kn_ids: Collection[str] | None
) -> int:
    """Bring the tags of these objects, or of all, to their current claims and records.

    Return how many current claims give no tag: they name no concept of their scheme, or a condition.
    """
    table, claims = tag_table(), evidence["claims"]
    classified = claims.c.field_id.startswith(PREFIX, autoescape=True)
    if kn_ids is None:
        objects = set(connection.scalars(sa.select(claims.c.kn_id).where(classified).distinct()))
        objects |= set(connection.scalars(sa.select(table.c.entity_id).distinct()))
    else:
        objects = set(kn_ids)
    related = family(state, objects)
    fields = {
        row["field_id"] for row in lookup(connection, claims, claims.c.kn_id, related, classified)
    }
    stored = list(lookup(connection, table, table.c.entity_id, related))
    stated, unknown = _stated(connection, state, evidence, related, fields)
    given = (_followed(state, dict(row)) for row in stored if row["method"] != STATED)
    replace_rows(connection, table, stored, [*stated, *given])
    return unknown


def _stated(
    connection: Connection,
    state: State,
    evidence: Tables,
    related: Collection[str],
    fields: Collection[str],
) -> tuple[list[Row], int]:
    """The tags that the current claims of these objects give, and how many give none."""
    if not fields:
        return [], 0
    claims = related_claims(connection, evidence, related, fields)
    ended = replaced_from([*claims, *withdrawals(connection, evidence, claims)])
    current = [item for item in claims if _holds(item, ended)]
    schemes = _schemes(connection, current)
    found: dict[tuple[str, str, str], list[Claim]] = {}
    unknown = 0
    for item in current:
        owner = claim_owner(state, item.kn_id, item.record_id, item.source_version_id)
        if owner is None or owner not in related:
            continue
        concept = _concept(item, schemes)
        if concept is None:
            unknown += 1
            _report(item)
        else:
            found.setdefault((owner, concept, item.record_id), []).append(item)
    rows = (_tag(key, items, ended) for key, items in found.items())
    return [row for row in rows if row is not None], unknown


def _holds(claim: Claim, ended: Mapping[str, datetime | None]) -> bool:
    """Whether a claim states a classification, and no successor replaced it from the start."""
    replaced = claim.key in ended and ended[claim.key] is None
    return not replaced and not isinstance(claim.value, Missing)


def _concept(claim: Claim, schemes: Mapping[str, str]) -> str | None:
    """The concept of the scheme that a claim states without a condition, which a tag cannot hold."""
    if claim.conditions or not isinstance(claim.value, ConceptValue):
        return None
    concept = claim.value.concept
    return concept if schemes.get(concept) == classified_scheme(claim.field_id) else None


def _schemes(connection: Connection, claims: Iterable[Claim]) -> dict[str, str]:
    """The scheme of each stored concept that the claims name."""
    named = {item.value.concept for item in claims if isinstance(item.value, ConceptValue)}
    table = _concepts()
    return {row["id"]: row["scheme_id"] for row in lookup(connection, table, table.c.id, named)}


def _report(claim: Claim) -> None:
    report = {"event": "classification_unknown", "field": claim.field_id, "claim": claim.key}
    _LOG.warning(json.dumps({**report, "subject": claim.kn_id}))


def _tag(
    key: tuple[str, str, str], claims: list[Claim], ended: Mapping[str, datetime | None]
) -> Row | None:
    """One tag of a record and a concept. A scheduled change of it continues the one in force."""
    parts = sorted(_intervals(claims, ended), key=_start)
    if not parts:
        return None
    (first, (start, _)), (_, (_, end)) = parts[0], parts[-1]
    entity, concept, record = key
    return {
        "entity_id": entity,
        "concept_id": concept,
        "record_id": record,
        "method": STATED,
        "evidence_id": first.evidence.key,
        "verification_state": UNREVIEWED,
        "valid_from": start,
        "valid_to": end,
    }


def _intervals(
    claims: Iterable[Claim], ended: Mapping[str, datetime | None]
) -> Iterator[tuple[Claim, Interval]]:
    for item in claims:
        start = None if item.valid_from is None else item.valid_from.at
        ends = [None if item.valid_to is None else item.valid_to.at, ended.get(item.key)]
        end = min((at for at in ends if at is not None), default=None)
        if start is None or end is None or start < end:
            yield item, (start, end)


def _start(part: tuple[Claim, Interval]) -> tuple[bool, str, str]:
    """An open start comes first. The claim key settles equal ones."""
    claim, (start, _) = part
    return start is not None, "" if start is None else start.isoformat(), claim.key


def _followed(state: State, row: Row) -> Row:
    """A tag of an import, for the object that now holds the record which states it."""
    return {**row, "entity_id": record_owner(state, row["entity_id"], row["record_id"])}
