"""The fetch ledger stores archive IDs and digests in the bytes that PostgreSQL stores."""

from hashlib import sha256
from pathlib import Path
from uuid import UUID

from tests.archive.committed import restore_committed


def test_ids_and_digests_are_binary_and_read_back_as_text(tmp_path: Path) -> None:
    import pyarrow.parquet as pq  # Keep pyarrow threads out of forked tests.

    from kn.archive.ledger import FetchLedger

    root = tmp_path / "archive"
    restore_committed("committed-v1", root)
    ledger = FetchLedger(root, tmp_path / "index")
    ledger.reindex()
    rows = {row.record_id: row for row in ledger.query()}
    stored = [
        row
        for path in (tmp_path / "index").rglob("*.parquet")
        for row in pq.read_table(path).to_pylist()
    ]
    assert rows and len(stored) >= len(rows)
    for item in stored:
        row = rows.get(UUID(bytes=item["record_id"]).urn)
        if row is None:
            continue
        assert item["fetch_id"] == UUID(row.fetch_id).bytes
        assert row.capture is not None
        assert item["capture"]["payload_sha256"] == bytes.fromhex(row.capture.payload_sha256)
        assert len(item["capture"]["config_sha256"]) == sha256().digest_size
    known = next(iter(rows.values()))
    assert ledger.locate_batch(known.fetch_id) is not None
    assert ledger.locate_batch("not-an-archive-id") is None
