# 0077 -- book-ocr-release-repin

## Work contract

````markdown
#### book-ocr-release-repin

The book import pins the book-ocr release candidate. The final release follows the owner's checks
and the consumer verification, and KN must re-pin it without silently accepting a contract change.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Dependencies: The book-ocr `v1.0.0` tag and its release notes; until it exists the task waits.
- User-visible outcome: KN's `dev` extra and lock pin the final release, and the book tests pass
  against its fixture.
- Scope boundary: The pin, the lock, `PINNED_CONTRACTS`, and the integration design. A changed
  package schema version or digest reopens the consumer acceptance in both repositories instead
  of being absorbed here.
- Data and artifact paths: `pyproject.toml`, `uv.lock`, `src/kn/books/contract.py`,
  `docs/design/integrations/book-ocr.md`.
- Execution path: Re-pin, compare every contract digest with the release notes, and run
  `tests/books/`.
- Acceptance gates: The digests equal the release notes or the difference is routed to both
  consumer acceptances; `tests/books/` passes against the final fixture; `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).
````

## Implementation

The `dev` dependency and lock pin book-ocr `v1.0.0` at `a245dc9`. kn-ontology comes
through book-ocr from `c14010b`. The source template and reader pin package `2.0.0` and the
eight digests from the published notes. The reader checks the role-specific contract identities
and resolves tagged page locators in the `kn-ontology.*` members. A pre-migration run of the
fixture tests refused the new package and profile. The final book tests exercise the migrated
template and refuse contract drift before staging.

## Acceptance evidence

On 2026-12-07, on the GeForce RTX 5050 Laptop host using the CPU, `kn book import` staged the
synthetic release fixture and the mounted MinerU Standard pilot package from the aerospace
engineering handbook (PDF pages 18, 131, 258, 768, 963, and 1006). Both used a private local-only
source profile and returned `not_modified` on repeat.

| Package | Members including manifest | Documents | Evidence spans | Classification |
| --- | --- | --- | --- | --- |
| Release fixture | 27 | 5 | 53 | 20 accepted concepts, one duplicate, eight typed terms, 12 mappings, five open proposals and seven relations needing mapping, three marker proposals rejected |
| Six-page pilot | 35 | 7 | 80 | 43 accepted concepts, one typed term, 18 open proposals and three relations needing mapping |

Both had export audience `none` and no refused spans. The scan-condition member accounts for the
extra member relative to the candidate. The pilot's concept and proposal counts rose from
42 and 16 after the upstream index and publication changes. Evidence span and relation counts
matched the candidate. A further refusal, incomplete citation or changed repeat status would
reopen consumer acceptance.

All eight runtime allowlist entries match both the published notes and the installed library's
manifest. The 34 book tests passed with the PostgreSQL archive cases enabled.
`make ci` passed 1,703 lightweight tests and deselected 234 local-only cases. The owner requested
verification of the working tree before committing it. The importer code digest used in both
staged runs was `385ee1ee77da8b15f5fdefe5ab50ce72248fc6ce1f006816a12145fc9fb32d47`.

## Handoff

The release re-pin, scan-condition, and archive acceptance leave the KN plan. The task count
goes from 104 (92 agent, 12 human) to 101 (89 agent, 12 human). The `book-sources` capability
remains planned for export exclusion and its audit.
