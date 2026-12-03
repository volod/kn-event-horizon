# Record 0070 - Dataset package locations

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
| PKG-03 | blocker | The original SATCOM directory, ZIP and archive for the documented `7ec6001f...` snapshot were absent. The production Make path was exercised with the checked-in sample. | Ingestion engine. Original-package acceptance remains open in `dataset-package-locations`. |

## Acceptance evidence

Status: open for the original-package run.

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
- The sample has a different hash from the original `7ec6001f...` snapshot. A read-only query
  against the local governed database also returned false for that import ID. Restore the
  original package and seed that snapshot before repeating the ZIP no-op check. The live Drive
  run remains in `publish-satcom-drive-package`.

## Handoff

Plan counts stayed at 111 tasks, with 98 agent tasks and 13 human tasks. `CLEAR` moved from 84
to 83 and `RUN NEEDED` from 14 to 15. The ingestion-engine capability remains planned pending
its audit. `dataset-package-locations` retains its dependent tasks until the full-package run
passes.
