"""Move the values of withdrawn captures to the kept captures that repeat them.

A confirmation says that its capture stated the value of a claim. When the capture of the claim is
withdrawn, the first of its kept confirmations becomes the claim in that place, and the others
confirm this one. A rebuild meets the same captures in the order of the journal and makes the same
claim (`kn.identity.tracking.renewal`).
"""

from collections.abc import Collection, Iterator, Mapping, Sequence
from itertools import batched

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.model import Claim, Confirmation, Evidence
from kn.evidence.read import LOOKUP_BATCH, evidence_of, lookup, stored_claims
from kn.evidence.records import Record
from kn.evidence.store import record
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.model import SourceKey
from kn.identity.state import State
from kn.identity.tracking.order import Observation
from kn.identity.tracking.sightings import Sightings
from kn.identity.tracking.slots import Baseline, Repeats, SlotKey, baseline
from kn.identity.tracking.stored import Stored
from kn.identity.tracking.writer import SqlClaims, Withdrawals

type Tables = Mapping[str, sa.Table]


def renew(
    connection: Connection,
    tables: Tables,
    state: State,
    withdrawals: Withdrawals,
    gone: Sequence[str],
) -> None:
    """Renew the claims with this withdrawn evidence whose value a kept capture repeats."""
    claims, confirmations = tables[Claim.TABLE], tables[Confirmation.TABLE]
    index, withdrawn = SqlClaims(connection, tables, withdrawals), set(gone)
    for group in batched(gone, LOOKUP_BATCH):
        cited = sa.select(claims.c.claim_key).where(claims.c.evidence_id.in_(group))
        kept: dict[str, list[Confirmation]] = {key: [] for key in connection.scalars(cited)}
        for item in _confirmed(connection, tables, kept):
            if item.evidence.key not in withdrawn:
                kept[item.claim_key].append(item)
        for claim, place, made in _placed(connection, tables, kept):
            rows = _renewed(state, index, claim, place, made, kept[claim.key])
            old = confirmations.c.claim_key == claim.key
            connection.execute(confirmations.delete().where(old))
            record(connection, rows, tables)


def _confirmed(
    connection: Connection, tables: Tables, keys: Collection[str]
) -> Iterator[Confirmation]:
    confirmations, records = tables[Confirmation.TABLE], tables[Evidence.TABLE]
    rows = list(lookup(connection, confirmations, confirmations.c.claim_key, keys))
    evidence = {
        row["evidence_id"]: evidence_of(row)
        for row in lookup(
            connection, records, records.c.evidence_id, {row["evidence_id"] for row in rows}
        )
    }
    for row in rows:
        yield Confirmation(
            claim_key=row["claim_key"],
            source_version_id=row["source_version_id"],
            evidence=evidence[row["evidence_id"]],
            observed_at=row["observed_at"],
            recorded_at=row["recorded_at"],
        )


def _placed(
    connection: Connection, tables: Tables, keys: Collection[str]
) -> Iterator[tuple[Claim, WithdrawnClaim, str | None]]:
    """Each claim with the place that it holds, and the change set that made the place."""
    found = stored_claims(connection, tables, keys)
    named = {claim.place for claim in found}
    places, status = tables[WithdrawnClaim.TABLE], tables[ClaimEvidenceStatus.TABLE]
    held = {
        row["claim_key"]: WithdrawnClaim.of(row)
        for row in lookup(connection, places, places.c.claim_key, named)
    }
    made = {
        row["claim_key"]: row["change_set_id"]
        for row in lookup(connection, status, status.c.claim_key, named)
    }
    return ((claim, held[claim.place], made[claim.place]) for claim in found)


def _renewed(
    state: State,
    index: SqlClaims,
    claim: Claim,
    place: WithdrawnClaim,
    change_set_id: str | None,
    kept: list[Confirmation],
) -> list[Record]:
    """The claim that takes the place, if a kept capture states its value, and what confirms it.

    A rebuild meets the captures in the order of the journal. The change set of a late version comes
    first: it made newer observations state their reading again, in their declared order.
    """
    slot, key = (claim.field_id, claim.source_item_key), claim.place
    rows = Sightings(Stored(claim.record_id, index))
    rows.stored.left[key] = place
    source = state.versions[place.source_version_id].record
    again = (
        None
        if change_set_id is None
        else _restated(state, source, slot, place.source_version_id, change_set_id)
    )
    if again is not None:
        item, claims = again
        rows.repeat(slot, key, item, place.recorded_at, claims)
    for row in sorted(kept, key=lambda entry: _position(state, entry)):
        version_id, evidence = row.source_version_id, row.evidence
        rows.sight(slot, key, version_id, evidence, row.observed_at, claim)
    return rows.result


def _position(state: State, item: Confirmation) -> int:
    """The journal position of the observation that a confirmation records."""
    version_id, fetch_id = item.source_version_id, item.evidence.fetch_id
    if state.versions[version_id].fetch_id == fetch_id:
        return state.positions[version_id]
    return state.sightings[version_id, fetch_id]


def _restated(
    state: State, record: SourceKey, slot: SlotKey, version_id: str, change_set_id: str
) -> tuple[Repeats, list[Baseline]] | None:
    """What the change set of a late version made a newer one state again, and the claims before it."""
    made = state.changes[change_set_id]
    change = next((item for item in made.changes if item.slot == slot and item.restated_by), None)
    if change is None:
        return None
    known = baseline(state, record, state.positions[change_set_id])
    late = Observation.recorded(state, made.version_id)
    found = known.made(change, change_set_id, late, made.before).restated
    items = (item for claim, item in found if claim.version_id == version_id)
    return next(((item, known.claims(slot)) for item in items), None)
