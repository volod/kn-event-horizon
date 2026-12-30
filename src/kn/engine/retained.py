"""What a run may still use of the archive: which content counts, and which source may load."""

from collections.abc import Iterable

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.catalog import is_withdrawn
from kn.archive.model import BatchKey
from kn.archive.rules import read_rules
from kn.engine.outcomes import CONTENT_PURGED, RunFailure
from kn.engine.quality.report import QualityReport
from kn.evidence.store import evidence_tables
from kn.evidence.withdrawn import WithdrawnClaim
from kn.sources.config.schema import CrawlerConfigError


def require_retained_source(archive: Archive, source_id: str) -> None:
    """Refuse a run of a source that the retention policy ended, before its first request."""
    if source_id in read_rules(archive.root).ended:
        raise CrawlerConfigError(
            ("identity", "source_id"),
            "retentionEnded",
            "the retention policy withdraws every capture of this source; end that rule first",
        )


def check_retained_source(archive: Archive, source_id: str) -> None:
    """The same for a load, which holds the lock of a sweep. The rule can have come after the fetch."""
    if source_id in read_rules(archive.root).ended:
        raise RunFailure("permission_denied", "blocked")


def is_batch_retained(archive: Archive, key: BatchKey) -> bool:
    """Whether every capture of a loaded batch is kept. Otherwise its content is no longer known."""
    return not any(
        is_withdrawn(archive.root, item.record_id, item.revisit_of)
        for item in archive.batch(key).captures
    )


def purged_report() -> QualityReport:
    """The report of a run that loads nothing, while purged content stays out."""
    report = QualityReport()
    report.note(CONTENT_PURGED)
    return report


def withheld_claims(connection: Connection, archive: Archive, keys: Iterable[BatchKey]) -> int:
    """How many claims of kept batches stayed out, because their content was purged before."""
    cited = [item.record_id for key in keys for item in archive.batch(key).captures]
    table = evidence_tables()[WithdrawnClaim.TABLE]
    query = sa.select(sa.func.count()).where(table.c.archive_record_id.in_(cited))
    return connection.scalar(query) or 0
