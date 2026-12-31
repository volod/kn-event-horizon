"""Find the stored claims behind the identity statements of an export."""

from collections.abc import Collection, Iterable, Iterator, Mapping
from itertools import batched

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.model import Claim, Confirmation, Evidence
from kn.evidence.read import LOOKUP_BATCH
from kn.evidence.store import evidence_tables
from kn.evidence.withdrawn import WithdrawnClaim
from kn.interchange.export.evidenced import Cited
from kn.interchange.export.identity_origins import Origin


def find_evidence(connection: Connection, wanted: Collection[Origin]) -> Mapping[Origin, Cited]:
    """The claim that each statement made or confirmed.

    An identifier belongs to no field, so any claim of its record in the capture stands for it. None
    does when a claim of the record stays out there, because its content was purged before.
    """
    tables = evidence_tables()
    found: dict[Origin, Cited] = {}
    fields = {origin.field_id for origin in wanted if origin.field_id is not None}
    records = {origin.record_id for origin in wanted if origin.field_id is None}
    for origin, cited in _claims(connection, tables, fields, records):
        for key in (origin, Origin(origin.capture, origin.record_id)):
            if key in wanted and (key not in found or cited.claim_key < found[key].claim_key):
                found[key] = cited
    for origin in _withheld(connection, tables, records):
        found.pop(origin, None)
    return found


def _claims(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    fields: Collection[str],
    records: Collection[str],
) -> Iterator[tuple[Origin, Cited]]:
    claims, evidence = tables[Claim.TABLE], tables[Evidence.TABLE]
    confirmations = tables[Confirmation.TABLE]
    columns = (
        claims.c.claim_key,
        claims.c.record_id,
        claims.c.field_id,
        evidence.c.archive_record_id,
        evidence.c.rights,
        evidence.c.source_id,
    )
    made = claims.join(evidence, evidence.c.evidence_id == claims.c.evidence_id)
    repeated = claims.join(confirmations, confirmations.c.claim_key == claims.c.claim_key).join(
        evidence, evidence.c.evidence_id == confirmations.c.evidence_id
    )
    limits = [claims.c.field_id.in_(sorted(fields))] if fields else []
    limits += [claims.c.record_id.in_(group) for group in _groups(records)]
    for limit in limits:
        for joined in (made, repeated):
            for row in connection.execute(sa.select(*columns).select_from(joined).where(limit)):
                origin = Origin(str(row.archive_record_id), str(row.record_id), str(row.field_id))
                yield origin, Cited(str(row.claim_key), str(row.rights), str(row.source_id))


def _withheld(
    connection: Connection, tables: Mapping[str, sa.Table], records: Collection[str]
) -> Iterator[Origin]:
    table = tables[WithdrawnClaim.TABLE]
    for group in _groups(records):
        query = sa.select(table.c.archive_record_id, table.c.record_id)
        for row in connection.execute(query.where(table.c.record_id.in_(group))):
            yield Origin(str(row.archive_record_id), str(row.record_id))


def _groups(values: Iterable[str]) -> Iterator[tuple[str, ...]]:
    return batched(sorted(values), LOOKUP_BATCH)
