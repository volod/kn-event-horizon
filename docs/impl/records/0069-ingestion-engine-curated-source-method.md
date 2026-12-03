# Curated Source Method

## Work contract

```markdown
#### curated-source-method

Facts without a permitted machine-readable source need a disciplined manual path.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The [mapping rules](current/ingestion-engine.md#mapping-rules) and
  [quality rules](current/ingestion-engine.md#quality-rules) that curated rows go through.
- User-visible outcome: Analysts add rows to `domains/<domain>/curation/` files, each with the cited
  URI, capture time, and curator. `kn source run` loads them through the same mapping and
  validation, and stores WARC captures of cited pages where permitted.
- Scope boundary: The curated file format, its validation, and evidence capture. A curated claim
  takes the rank of the source it cites in [canonical selection](current/evidence-model.md#canonical-selection).
  No editing UI.
- Data and artifact paths: `src/kn/engine/curated/`, `domains/fixture/curation/`,
  `tests/engine/`.
- Execution path: Fixture curated files with valid, missing-evidence, and conflicting rows.
- Acceptance gates: A row without a cited URI and capture time is rejected. Conflicts reach the
  review queue. Rebuild reproduces curated claims.
- Documentation target: `current/ingestion-engine.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

The [mapping and quality prerequisite](0068-ingestion-engine-mapping-and-quality-rules.md)
was accepted before implementation. Curated JSON goes through the installed domain parser and
the shared snapshot mapping, quality, identity, fact and checkpoint transaction. A row cites
an HTTP(S) URI, an offset-aware capture time and a curator. A reviewed HTTPS host-to-catalogue
mapping assigns rank to the citation, while the ingestion source remains the record owner.

The local method accepts optional analyst-supplied HTML for hosts whose retention is approved.
It archives each permitted copy alongside the exact observation files and reviewed profile as
WARC resources. The row's evidence keeps the original observation file and JSON Pointer. The
cited URI and capture time locate its HTML copy in the same manifest. The fixture verifies
zero requests, idempotent reruns, and recovery from WARC after interruption.

The evidence contract adds a nullable `cited_source_id`. Null keeps existing evidence keys,
verification targets and lineage output stable. A change to the citation URI or cited source
changes the tracked reading so that an attribution correction supersedes the prior claim.
Development rebuild restores the curated batches using the committed WARC and identity journal
before replaying review decisions.

## Acceptance evidence

Status: accepted.

- The CLI fixture quarantines the row without URI and capture time. The two usable rows produce
  claims on one KN object with `first_party` rank, and `kn review list` shows their conflict.
  The permitted copy replays byte for byte from its WARC record. The run reports zero requests.
- The fixture refuses an unapproved attachment and a secret in a citation. It retries an
  interrupted load after the observation directory has been removed. It also corrects a
  citation and runs `kn db rebuild` twice with the directory absent. Claims, evidence,
  canonical facts, selection outcomes and review items match the live load.
- The first `make ci` exposed two CLI regressions. The evidence contract digest changed, so
  the contract-lint golden was refreshed. Lineage omitted empty citation attribution to
  preserve ordinary claim output.
- `make ci` passed with 1660 tests. `make lint-md` and `git diff --check` also passed.
- `make test-integration` passed 209 tests on its first run. Seven failed while local
  PostgreSQL suites overlapped or before the lineage output fix. PostgreSQL reported
  `tuple concurrently updated` while altering cluster roles. The serial run on a fresh
  disposable database passed all 11 selected tests, including all five curated cases and
  the six failed non-heavy tests. The heavy identity throughput benchmark was excluded from
  the serial rerun. It has a pre-existing timing failure recorded in
  [record 0068](0068-ingestion-engine-mapping-and-quality-rules.md#acceptance-evidence).
- The serial run used `pytest -m "integration and not heavy"` with
  `tests/engine/test_curated_run.py` and the failed identity, lineage, model baseline and
  rebuild cases. Its launcher, test artifacts, and `integration.xml` are under
  `$DATA_DIR/ingestion/curated-0069-A58uCZyx/`. The launcher dropped its scratch database
  after the run. `make db-up` returned an upgrade error on the existing development database.

## Handoff

The next agent task is `dataset-package-locations`. `rebuild-from-raw` and
`ingestion-engine-implementation-audit` use the completed curated method. The
`ingestion-engine` capability stays planned until its group audit.

`make plan-status` went from 112 to 111 tasks, from 99 to 98 agent tasks, and from 85 to
84 CLEAR tasks. It reports 13 human tasks and 56 agent tasks with human prerequisites.
