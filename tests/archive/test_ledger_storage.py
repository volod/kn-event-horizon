"""The fetch ledger stores archive IDs and digests in the bytes that PostgreSQL stores."""

from functools import partial
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest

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


@pytest.mark.parametrize("statistics", [True, False])
def test_key_columns_have_a_fixed_width_and_need_no_statistics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statistics: bool
) -> None:
    """A reader of another engine finds 16 plain bytes, and row group bounds change no result."""
    import pyarrow.parquet as pq  # Keep pyarrow threads out of forked tests.

    from kn.archive import Archive
    from kn.archive.ledger import FetchLedger

    root = tmp_path / "archive"
    restore_committed("committed-v1", root)
    ledger = FetchLedger(root, tmp_path / "index")
    monkeypatch.setattr(pq, "ParquetWriter", partial(pq.ParquetWriter, write_statistics=statistics))
    ledger.reindex()
    paths = list((tmp_path / "index").rglob("*.parquet"))
    assert paths
    for path in paths:
        metadata = pq.read_metadata(path)
        columns = {
            column.path: (column.physical_type, column.length, column.logical_type.type)
            for column in map(metadata.schema.column, range(metadata.num_columns))
        }
        for name in ("record_id", "fetch_id", "revisit_of", "withdrawn_by"):
            assert columns[name] == ("FIXED_LEN_BYTE_ARRAY", 16, "NONE")
        for name in ("payload_sha256", "config_sha256", "code_sha256"):
            assert columns[f"capture.{name}"] == ("FIXED_LEN_BYTE_ARRAY", 32, "NONE")
        assert metadata.row_group(0).column(0).is_stats_set is statistics
    replayed = list(Archive(root).iter_metadata())
    assert [row.record_id for row in ledger.query()] == [item.record_id for item in replayed]
    for item in replayed:
        assert ledger.locate_batch(item.record_id) == item.batch
        assert ledger.locate_batch(item.fetch_id) == item.batch
