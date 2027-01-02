# Durable Raw Archive

The local archive commits approved captures and replays retained bytes by record ID or fetch ID.
It uses WARC 1.1 via `warcio` and streamed, SHA-256-addressed blobs. The Python entry point is
`kn.archive.Archive`. The operator commands cover verification, reindex, retention enforcement,
and purge recovery. See the
[raw archive specification](../../design/spec.md#raw-archive) and the [format decision](../future-research.md#raw-archive-format-selection----avro-and-iceberg-for-the-raw-archive).

## Configure and verify

Set `KN_RAW_ARCHIVE_DIR` in the environment or the checkout's `.env`. The environment takes
precedence, and relative paths resolve from the checkout root. The archive root is required for
the command and for `Archive.configured()`. An archive-only run can leave `KN_RAW_INDEX_DIR` unset.

```bash
export KN_RAW_ARCHIVE_DIR=local/raw-archive
kn raw verify
kn --json raw verify
```

Verification reads committed manifests, objects, WARC records, revisit targets, tombstones,
and purge records offline. It checks paths, byte lengths, SHA-256 digests, gzip member
boundaries, and capture schema versions, then reports batch, retained capture and tombstone
counts. If purged objects are present, verification exits 1 with `status: purge_required`
and `restored_purges` listing each affected record ID. A storage integrity error exits 1 with
`E_RAW_ARCHIVE` and a reason code. Run full verification against a quiescent archive.

Verification cannot see a batch directory that disappeared as a whole, because the archive keeps
no list of its batches. A later reindex against the previous fetch ledger view reports such a
loss, as described below.

## Commit and replay

Pass a `BatchKey` and an iterable of `Capture` values to
`Archive.commit(batch, captures, limits=..., redaction=...)`. Capture inputs and policy types live
in `kn.archive.model`. The caller supplies the approved body stream, fetch time, crawler
configuration and code digests, and the approved access, expiry, and deletion scope. Use stable
run, batch, and capture keys. Reusing a committed batch key returns its manifest and IDs without
consuming the supplied streams. Allocate a new key for new input.

For HTTP, supply the entity body after transfer framing has been removed and before content
decoding. The archive writes a WARC response, a linked request with approved headers, and linked
JSON metadata. It retains no request body. Other WARC inputs produce resource records. A blob
capture stores the exact bytes under their SHA-256 with a separate JSON descriptor. For opaque
packages, unpacking and package-level limits belong to the package reader.

Redaction drops URI user information, fragments, common credential query parameters, and declared
secret query parameters. HTTP headers use allowlists. Pass source-specific secret header names and
known secret values through `Redaction` so reflected values can also be excluded. The caller
approves the unmodified response body for retention. Each capture must fit the caller's retained
and decoded byte budgets. HTTP identity, gzip, and zlib-wrapped deflate encodings are supported.
WARC is capped at 16 MiB of retained payload per capture and each batch holds up to 256 captures.

Set `Capture.revisit_of` to a previously committed WARC response's record ID and supply the
later response bytes. Reuse requires the same source, a matching retained GET or HEAD request,
identical payload bytes, and the same access, expiry, and deletion scope. A request that required
redaction or had omitted headers falls back to a full response when submitted without
`revisit_of`.

Use `Archive.batch(key)` to open a committed manifest by `BatchKey`. Use
`Archive.metadata(record_or_fetch_id)` for a metadata-only read and
`Archive.replay(record_or_fetch_id, binary_output)` to verify and write the retained body.
`Archive.iter_metadata()` yields retained metadata in the declared capture order: UTC capture time,
then domain, source ID, run ID and batch ID, then the order of the commit in the batch
(`kn.archive.model.capture_order`). Archive IDs take no part. For batches of one instant this order
only makes the listing repeatable. A database rebuild takes their load order from the identity
journal and logs a warning when the journal names none of several batches of one source and instant.
Readers
accept capture metadata version 2 and reject every other version. `Archive.configured()` uses the
ledger when configured. An explicit `Archive(root, index_root=...)` can opt in, and
`Archive.configured(use_index=False)` forces archive-only operation. ID lookup uses the index to
find the batch, confirms the ID against its committed manifest, and applies current tombstones
before reading. A missing row or unreadable index falls back to committed manifests.
`Archive.iter_metadata()` always reads from the archive.

## Rebuild and query the fetch ledger

Set `KN_RAW_INDEX_DIR` explicitly in the environment or checkout's `.env`. Use a dedicated
directory outside the archive, with neither root inside the other. Paths resolve as they do for
the archive. After losing the index or restoring the archive to a different root, run a full
reindex. The archive and its tombstones contain the data needed to rebuild it.

```bash
export KN_RAW_ARCHIVE_DIR=local/raw-archive
export KN_RAW_INDEX_DIR=local/raw-index
kn --json raw reindex
kn raw reindex --domain space --source space:example \
  --since 2026-01-01T00:00:00Z --before 2026-02-01T00:00:00Z
```

All scope options are optional. A qualified source ID implies its domain. Times include a UTC
offset, with an inclusive lower bound and an exclusive upper bound. A time without an offset, or
[outside the calendar](data-contracts.md#stated-timestamps) in UTC, fails with `index_scope` before the
index changes. A capture time, a withdrawal time or the `--at` of `kn raw enforce-retention` fails in
the same way with `capture_time` or `withdrawal_input`. A scoped rebuild keeps
coverage outside that scope, including outside rows on the same day. The result reports schema
version, partition count, covered captures, and retained captures as counted at publication.

Reindex compares the previous view with the archive in its scope. If a covered capture is no
longer in any committed batch and has no tombstone, reindex fails with `capture_lost` and keeps
the previous view. Restore the missing batches from a backup, or accept the loss by removing the
index root's contents and running a full reindex from the archive alone. A full reindex skips the
comparison when the previous view is unreadable, because it replaces that view.

`kn.archive.ledger.FetchLedger.configured()` exposes `query(CaptureScope(...))` for the published
metadata, `coverage()` for publication counts, and `covered(scope)` for the exact committed batch
and capture IDs included in those counts. `CaptureScope` lives in `kn.archive.ledger_model`.
Query rows are in the declared capture order, as in archive replay. Query results cover
the published inputs and apply current archive tombstones, including a revisit's target.
Captures committed since publication resolve by ID through `Archive` and enter the query view on
the next matching reindex.

The version 2 projection stores stable IDs, batch keys, the place in the batch, UTC fetch time,
revisit links, redacted origin, HTTP status, MIME type, payload, configuration and code digests,
sizes, and archive-relative payload locators with WARC offset and length. A covered withdrawal
records its ID and the responsible tombstone without a capture payload locator or descriptor fields.
Reindex reads descriptors and checks live object lengths without decompressing response bodies. Use
`kn raw verify` to verify full object and payload digests.

Ledger version 3 stores record and fetch IDs as 16-byte and digests as 32-byte binary columns. A
view of another version is refused until `kn raw reindex` writes it again.

Point lookup currently searches the partition ID columns with a Parquet predicate and reads a
single archive manifest on a hit. Time-scoped reindex scans manifests for the selected sources
and reads descriptors only for the selected captures.

Reindex stages Parquet files in batches by domain, qualified source, and UTC day under the index
root. It hard-links untouched partitions and atomically replaces `CURRENT` with the generation
and its coverage. A failure before replacement leaves the previous view readable. If the
directory sync fails after replacement, `index_publication_uncertain` means the new complete view
is visible but its durability is uncertain. Reindex can be retried. Readers pin their generation
and a later publication can reclaim old generations once those readers finish.

## Layout and withdrawal

The POSIX filesystem implementation stages commits and tombstones under
`staging/_sources/<domain>/<source-id>/` on the archive filesystem. It syncs the files and
directories, publishes one batch directory atomically, and syncs the publication path. Writers for
different sources use separate locks. A revisit commit and a withdrawal read only their own
source's batches. The next commit or withdrawal for a source removes the `pending-*` directories
that an interrupted writer for that source left. Reindex does the same for `staging/` in the index
root under its lock. Each committed directory
under `captures/<domain>/<source-id>/<run-id>/<batch-id>/` holds `manifest.json` and one subdirectory
per capture. Manifest version 1 records the capture time range, stable IDs, relative object paths,
sizes and SHA-256 digests, and per-record compressed offsets and lengths for WARC. Each capture
gets its own WARC segment or blob directory to support independent physical deletion. The WARC
metadata locator can be read directly without inflating the body.

Only the [retention sweep](ingestion-engine.md#capture-retention), `kn raw enforce-retention`,
withdraws a capture. `Archive` has no method for it, because the claims that cite a capture keep
their places and the archive does not know them. The sweep applies the reviewed policy and the
capture expiry, and it is refused before its first change when the database cannot name those
claims. It persists immutable tombstones under `tombstones/`, each with the reason code of its rule.
Tombstones hide affected captures from lookup and replay, including revisits of a withdrawn target.
For a purge scope, all affected captures get durable tombstones and purge records before isolated
objects are removed. Each `purges/<record-uuid>.json` document binds its version 1 record ID to the
SHA-256 of the encoded tombstone. Tombstones keep their version 1 format. The next sweep completes
interrupted publication or removal. A sweep scans every manifest. It takes one source lock at a time
and reads the capture descriptor to determine expiry and deletion scope. It returns the record IDs
of new withdrawals.

A tombstone whose batch is absent from the archive is kept as detached. It still counts as a
tombstone, makes a lookup of its record ID report `capture_tombstoned`, and suppresses the
capture and its revisits if the batch is restored later. A tombstone that names a capture which
its present batch lacks is refused with `tombstone_capture`.

## Back up and restore

Back up `captures/`, `tombstones/`, `purges/`, `claim-withdrawals/`, `http-profiles/`, `unchanged/`,
`loaded-packages/` and `retention-rules.json` with their relative paths. `unchanged/` holds the time
at which each source last showed nothing new, which
[replays compare](ingestion-engine.md#retry-and-replay). `loaded-packages/` names the packages that
[a rebuild loads](ingestion-engine.md#packages-that-were-loaded).
[Development rebuild](ingestion-engine.md#rebuild-from-raw) uses the profiles to replay HTTP
captures. `locks/` and `staging/` hold no committed state. Use a filesystem snapshot for a coherent
live copy. For a direct copy, pause capture and retention and copy the directories together so the
backup includes each purge's tombstone and each withdrawal's receipts.

Restore the backup at the desired archive root and apply the current `tombstones/`, `purges/`,
`claim-withdrawals/` and `retention-rules.json` before opening reader access. A database rebuild
refuses tombstones without their receipts with `claim_withdrawal_missing`. Run
`kn --json raw verify`. Its `restored_purges` list includes a capture when any object covered by its
purge remains, including after an interrupted purge. Run `kn raw reapply-purges` to remove those
objects using the current archive root. Run verification again and, if using the ledger, run
`kn raw reindex`. A retained index covering captures committed after the backup reports
`capture_lost`. Replay by ID works with the index root unset.

## Move to another computer by hand

Until `make data-sync` exists, move the whole data lake and never a part of it:

1. Stop every KN command on the first computer.
2. Copy the archive root and, from `DATA_DIR`, the directories `identity/`, `decisions/`,
   `exchange/` and `investigations/` that exist. Copy them to an empty target. The archive alone
   gives every object a new KN ID and loses the decisions.
3. Put the copy on an ext4 disk or into one `tar` file. Directory names of sources contain a colon, which
   exFAT, FAT32 and NTFS refuse.
4. On the second computer set `KN_RAW_ARCHIVE_DIR`, then run `make bootstrap`, `make db-up`,
   `make db-rebuild` and `kn raw verify`.

Never copy the folders of two computers into each other. The rebuild then leaves out the captures of
one of them and still reports `verified`.

## Independent checks and verification

`tests/archive/test_independent.py` reads a segment of every record kind with FastWARC
(`fastwarc`, pinned in the development extra), a WARC parser independent of `warcio`, in
`make ci`. It checks the version, record types, IDs, member offsets, block
digests, HTTP payload digests and revisit references. FastWARC defines a payload only for HTTP
messages. For resource and metadata records KN writes a payload digest equal to the block digest,
and a revisit names its target's payload digest, as WARC 1.1 allows. `fastwarc check` therefore
passes on block digests and reports payload failures for those records with `-p`. GNU `gzip -t`
accepts every segment.

`tests/fixtures/archive/committed-v1/` holds uncompressed records, descriptors and tombstones
written by the audited release, with the metadata and replay digests that it read back.
`tests/archive/test_committed.py` compresses each record into its own member, rebuilds the archive,
and requires the current code to read it identically. The fixture holds the current format only, and
a reviewed format change replaces it. Records are stored as `<role>.warc.txt` and blob bodies as
`blob.txt`, so `make fixture-check` scans them as text. The `.gitattributes` entry keeps the CRLF
framing of the records unchanged.

## Known limitations

Each entry names the open task that owns it.

- No command shows whether the environment, the database and the archive fit the checkout after a
  change of the computer. The planned task `data-lake-status` owns this.
- A rebuild from an older copy of the archive and journals drops what only the database held,
  without a report. A rebuild without the journals gives new KN IDs, without a report. The planned
  task `data-lake-sync` owns this.
- A batch that no identity log names is left out of a rebuild as a failed load, also when it came from
  another computer, and neither the rebuild nor `kn raw verify` reports it. The planned task
  `data-lake-parted-histories` owns this.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- Read-time checks reapply the current default redaction. If a change treats another query parameter
  or header value as a credential, captures that hold one stop reading with `capture_redaction` or a
  related code. Withdraw and purge them with a policy that names their source, then fetch again. The
  error names the capture. Until then the sweep still ends every claim whose capture is withdrawn,
  but it loads no [kept copy](ingestion-engine.md#the-same-content-again) of a source with such a
  capture and lists the source in `sources_unread`. Other sources are not affected
  (`test_a_refused_capture_keeps_no_withdrawn_claim_current`). The `committed-v1` fixture makes such
  a change fail CI.
- A damaged manifest stops `kn raw verify`, the retention sweep, `Archive.iter_metadata()`, reindex
  and lookups that scan the archive. With the index, lookups of other batches still resolve. Restore
  the batch from a backup. Reopen if recovery needs partial replay while a batch is lost.
- Request records hold the request line and the approved headers. They have no `Host` header,
  because the target is in `WARC-Target-URI`. Reopen if an external replay tool needs one.
- Metadata-only reads and reindex check object presence and size, not body digests. Replay and
  verification check every digest.
