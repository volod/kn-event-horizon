# Interchange package import

## Work contract

```markdown
#### interchange-package-import

A package must come back into KN as evidence, with its identity and provenance intact.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: The [upgrade chain](current/data-interchange.md#schema-evolution).
- User-visible outcome: `kn interchange import <package>` commits the original ZIP as a blob
  capture and loads it through the engine. KN IDs resolve directly for the same producer, and
  identifiers and attributes resolve them for other producers. Each imported claim cites the
  package and the original provenance reference.
- Scope boundary: The package source method under the same update policies (a package never
  clears or deletes by omission), rights checks on import, and round-trip tests. Packages from
  other producers default to `owner_private` rights until reviewed.
- Data and artifact paths: `src/kn/interchange/importer.py`, `tests/interchange/`,
  `tests/integration/`.
- Execution path: Export a fixture domain, rebuild empty, import, and compare.
- Acceptance gates: The round trip into an empty rebuild reproduces objects, KN IDs, values, missing
  reasons, and provenance references, including every mapped field of one row of each supply
  table (`tests/supply/fixtures.py`). A second import is idempotent. A delta package changes only
  its fields. An older upgradable package imports through the chain. A package with a forbidden
  licence is refused.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Status: accepted. Initial `make plan-status`: 144 tasks, 120 agent, 24 human; agent tasks with
human prerequisites 81; BLOCKED BY HUMAN=10, CLEAR=106, HUMAN-GATED=14, RUN NEEDED=14;
DELIVERY=137, MODEL=7. Priority agent task: `interchange-package-import`.

`kn interchange import` opens the ZIP, upgrades it in memory, commits the original bytes, and
loads stated fields through the ingestion engine. The blob batch id is `interchange` and the
MIME type is `application/zip`, so rebuild does not treat it as a prefetched source package.
`interchange:package` ranks as `first_party` inside `RankTable.rank`. The rank table stays limited
to catalogue sources.

A same-producer object is minted with the package KN ID before the load. Another producer is
resolved from identifiers and identity attributes, and its evidence rights are `owner_private`.
The original licence stays in the locator `claim:<claim_key>/<record_version>/<licence>`. Export
reads the claim key and record version from that locator.

An omitted field is not a delivery. A field that is empty on first sight creates no claim. A
later delta that empties a stated field records `source_empty`. Other missing reasons are claims
and are not canonical facts. Evidence class is `secondary`. A field that requires primary
evidence stays a claim. A high-impact field, other than an accumulate field, stays
`review_pending`. Stamps do not create local acceptance. Split is refused. A forbidden manifest
profile or field licence is refused before any write.

The supply mapping stays in `tests/interchange/supply_package.py`. The fixture adds a stub object
for a referenced KN ID that is not itself a supply row, so selection can resolve it. The returned
claim count is the change in `evidence.claims`.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Round trip of every mapped supply field | `tests/integration/test_interchange_import.py` rebuilds empty, imports one row of each supply table, and compares KN IDs, values, missing reasons, provenance, and the selection outcome each field policy allows |
| Second import is idempotent | The same test imports again, expects `claims == 0`, and expects the journal length to stay the same |
| A delta changes only its fields | The same test empties `part.description_short` at a later fetch time and expects one new `source_empty` claim |
| Rebuild restores the claims | The same test rebuilds and compares the interchange claim signature |
| Another producer stays private and links by identifier | `test_other_producer_stays_private_and_links_by_identifier` |
| An older package imports through the chain | `test_older_package_imports_through_the_fixture_chain` renames `part.mpn_code` with the fixture chain |
| A forbidden licence is refused | `tests/interchange/test_package_import.py` refuses a forbidden profile and a forbidden field licence before the archive exists |
| Commands | See the command block below |

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/test_package_import.py
source scripts/shared/common.sh && kn_load_env && kn_db_test_env
uv run pytest tests/integration/test_interchange_import.py
```

- `make ci`: passed. 2,021 unit tests passed and 260 integration or heavy tests were deselected.
  Catalog, contract, format, lint, typing, complexity, shell, fixture, doc-link, and spec-plan
  checks passed. The SQL round trip above is integration, so `make ci` does not run it. It passed
  separately against the local development database: 3 passed.

## Handoff

The task left the plan. `data-interchange-implementation-audit` no longer requires it.

`data-interchange` stays `planned` until that audit. Import evidence is secondary, so a
primary-only field is not a canonical fact, and a high-impact field other than accumulate stays
`review_pending`. Echoes that differ only by rounding, units or whitespace remain a claim. A
counterpart adapter remains later work. The committed upgrade chain still has no steps, so a
package older than `0.1.0` fails until a step is committed.

The next agent priority is `data-interchange-implementation-audit`.

Final `make plan-status`: 143 tasks, 119 agent, 24 human; agent tasks with human prerequisites
81; BLOCKED BY HUMAN=10, CLEAR=105, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=136, MODEL=7.

Affected capability: `data-interchange`.
