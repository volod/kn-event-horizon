# Record 0070 - Dataset package locations

Google Drive package support and its publication task were later withdrawn. See the
[current local workflow](../current/data-contracts.md#satcom-package-locations-and-staging).

## Work contract

```markdown
#### dataset-package-locations

The SATCOM package can only be read from a local directory, so the owner cannot publish a new
version on Google Drive for unattended re-import.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The [prefetched datasets](../design/spec.md#ingestion-engine) design and the current
  [SATCOM import](current/data-contracts.md#source-preservation-and-import). Unit tests use a local
  stub of the Drive API; the live run belongs to `publish-satcom-drive-package`.
- User-visible outcome: `KN_SATCOM_SOURCE` in `.env` selects a local directory, a local ZIP, or
  `gdrive:<file-id>`, and `make satcom-fetch` stages that package under
  `$KN_RAW_ARCHIVE_DIR/staging/space/satcom/<run-id>/` for `make satcom-import`. An unchanged Drive
  file ends `not_modified` after one metadata request.
- Scope boundary: The location resolver; the Drive v3 metadata and download client with a
  read-only service-account key from `KN_GDRIVE_CREDENTIALS_FILE`; SHA-256 verification; safe
  unpacking with file-count and size limits, the staging run directory with its manifest, and the
  SATCOM commands as the first user. The module names no dataset, so `prefetched-dataset-method`
  reuses it.
  This task stages packages for the existing import. Commit to the shared archive in
  `prefetched-dataset-method`. No scheduler, no other Drive operation, and no link-sharing URLs.
- Data and artifact paths: `src/kn/engine/packages/`, `Makefile`, `.env.example`, `pyproject.toml`,
  `uv.lock`, `$KN_RAW_ARCHIVE_DIR/staging/space/satcom/`, `tests/engine/`.
- Execution path: Write failing tests first: one snapshot identity from a fixture directory, its
  ZIP, and the Drive stub; `not_modified`; hostile ZIPs; a Google-native item; a SHA-256 mismatch; a
  missing key file; and no key path or token in logs. Then implement, adding `google-auth` as the
  one runtime dependency with its lock update.
- Acceptance gates: The prefetched-dataset evaluation items pass on fixtures without network access.
  `make satcom-fetch satcom-import` from a ZIP of `.data/satcom_enriched_package` reaches the
  existing snapshot `7ec6001f...` as a no-op. Output and logs hold no key material. `make ci`
  passes.
- Documentation target: `current/data-contracts.md` listed in the [areas index](current.md#areas).
```

## Implementation and decisions

- A dataset-neutral resolver and staging module support a directory, ZIP, or Drive file ID.
  SATCOM uses the shared member reader and the existing snapshot hash. The existing SQL
  projection, raw-cell preservation, and import archive consume the same validated bytes.
- Staging publishes the ZIP, unpacked package and manifest together. The per-location pointer is
  replaced atomically under a source-scoped lock. An invalid or interrupted fetch leaves the
  earlier stage selectable. Import verifies the member snapshot again. A corrupt Drive stage
  triggers a fresh download on the next fetch.
- SATCOM limits are 64 MiB compressed, 256 MiB unpacked and 512 files. ZIP members must be Stored
  or Deflate so the streaming read can enforce the declared output bounds.
- Drive operations use Google Auth for the read-only service-account assertion and the shared
  pinned-address TLS transport. Drive API traffic is fixed to `www.googleapis.com`, with a
  separate assertion exchange at Google's documented `oauth2.googleapis.com` token endpoint.
  The specification now distinguishes these two endpoints. Tests count one Drive metadata
  request and zero media requests on a cache hit.
- The paired Make targets wait for a successful fetch even under parallel Make. A standalone
  import with the source setting unset still supports the default directory without staging.
  See [SATCOM package locations and staging](../current/data-contracts.md#satcom-package-locations-and-staging).

## Findings

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| PKG-01 | major | Added reader regressions initially accepted Windows drive paths, the dot path, and colliding file/directory names. Staging could fail when writing the extracted tree. | Ingestion engine. Fixed path and collision validation before materialization. |
| PKG-02 | major | Added reader regressions initially accepted BZIP2 and LZMA. Python ZIP reads for those methods can decompress beyond the caller's requested read size in one step. | Ingestion engine. Fixed by admitting Stored and Deflate ZIP members. |
| PKG-03 | blocker | The original SATCOM directory, ZIP and archive for the documented `7ec6001f...` snapshot were initially absent. The production Make path was exercised with the checked-in sample. | Ingestion engine. Resolved with the owner-supplied enriched ZIP and the original-package run below. |

## Acceptance evidence

Status: accepted on 2026-12-03.

- The added tests first failed on missing staging behavior and on the unsafe ZIP cases above.
  The network-free suite now covers directory/ZIP/Drive identity, unchanged and republished ZIP
  responses, changed and mismatched downloads, recovery from a corrupt stage, ZIP refusals,
  Google-native and folder refusals, and missing credentials. The OAuth stub verifies the signed
  scope and fixed host. Debug-capture assertions confirm credential paths and bearer tokens are
  absent from logs.
- In a disposable PostGIS database, standalone `make satcom-import` imported the reference-closed
  sample as snapshot `c9cbe7dc80d0b65bb7929bd9eccce391c97639f786ffa6c54627a31a4cd009f0`.
  `make -j2 satcom-fetch satcom-import` with the sample ZIP and with the default directory staged
  that same hash and both reported `already_imported`. The staged ZIP matched the original
  fixture ZIP byte for byte, and the manifest covered 29 files. Evidence is in
  `$DATA_DIR/ingestion/dataset-locations-0070-VcLoGr8c/`.
- The first complete unit run exposed two stale test expectations. The import test now points
  its database stub at the SATCOM module, and the CLI goldens cover the new syntax and errors.
  The focused import, package, OAuth, and i18n suite passed 64 tests. The four CLI golden tests
  also passed separately.
- `make ci` passed with 1,683 tests and 218 local-only cases deselected.
- `make ci-local` initially reported 216 passed and two failures in its local suite. The
  PostgreSQL identity submit-cost benchmark measured 2.503 against a limit of 2, an existing
  failure reproduced on the unchanged tree in
  [record 0068](0068-ingestion-engine-mapping-and-quality-rules.md#acceptance-evidence).
- The local run found one more test hook in `test_rebuild_cli.py` that needed to patch the SATCOM
  module. The targeted rerun of `tests/integration/test_rebuild_cli.py` and
  `tests/integration/test_satcom.py` passed all three cases against fresh PostGIS. Evidence is in
  `rebuild-and-satcom.xml` in the run directory. The `make ci-checks` and `make lint-md` checks
  also passed after that test-only correction, and `make skos-reference-check` passed separately.

### Owner-supplied ASTRA ZIP

`KN_SATCOM_SOURCE=.data/satcom_astra_final_package.zip make satcom-fetch` staged all 71 files
under `$KN_RAW_ARCHIVE_DIR/staging/space/satcom/fc337597b1cc4d1fafcd8483d749de15/`. The staged ZIP
and source ZIP share SHA-256 `ebef6f5915e03eef250f74d4353a7e639c64c31577c31b24b40ba8eb15c3dae5`.
Recomputing the snapshot from the staged files gave
`85755cbd4681a7d649b234a0d2c7959e3dd271fd0c85ecc5e1ac830af93c4e53`.

`kn --json space satcom validate --staged` with the same location returned `E_INPUT`.
All 28 contracted CSV names and ordered headers are present in `reference_tables/`.
The importer expects those files in `reference_tables_enriched/`. An in-memory mapping to that
directory passed the existing row and reference checks for all 10,118 rows across 28 tables.
The staged ZIP and its member paths were preserved. No database import ran for ASTRA. Logs are in
`$DATA_DIR/ingestion/satcom-astra-staging-xbfZdlRj/`.

### Owner-supplied enriched ZIP

`$DATA_DIR/satcom_enriched_package.zip` validated 12,755 rows across 28 tables and reproduced
snapshot `7ec6001f0d41b91f287003ba00c893c08a96ba69ad0979d7fb1707ded6b0c7dd`. Its ZIP SHA-256
is `542a8bf8ada333c320bb875f17b428b80bd8c8e3baffa536a4acfc4bcf0672e5`.

A read-only query found the snapshot absent from the existing database. In disposable PostGIS,
`kn --json space satcom import <staged-package-directory>` seeded that snapshot.
`make -j2 satcom-fetch satcom-import` with `KN_SATCOM_SOURCE` set to the enriched ZIP staged
the same snapshot and reported `already_imported`. The 34-file stage and byte-identical ZIP
are under `$KN_RAW_ARCHIVE_DIR/staging/space/satcom/61e378dddcc74188b6521293048165e9/`.
Evidence is in `$DATA_DIR/ingestion/satcom-enriched-acceptance-wPwK85Gz/`.
The closing `make ci` run passed all checks and 1,683 unit tests.

## Handoff

Plan counts went from 111 to 110 tasks and from 98 to 97 agent tasks. The human count stayed
at 13, `CLEAR` stayed at 83, and `RUN NEEDED` moved from 15 to 14. The ingestion-engine
capability remains planned pending its audit. The next agent task is `prefetched-dataset-method`.
Live Drive publication and owner approval remain in `publish-satcom-drive-package`.
