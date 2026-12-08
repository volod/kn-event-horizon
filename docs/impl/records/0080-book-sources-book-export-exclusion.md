# Book export exclusion

## Work contract

```markdown
#### book-export-exclusion

The staged import marks a `local-only` book with no export audience, but no export path reads that
mark yet, so nothing proves that its rows stay out of dashboards, Obsidian exports, and
interchange packages.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Dependencies: The [book archive runner](current/book-sources.md#run-and-replay-an-enabled-book-source),
  the export audience in `kn.books.rights` and the rights filters of each export
  path that exists when the task starts: the Obsidian export, interchange package export, and the
  analytics marts.
- User-visible outcome: A `local-only` book's documents, evidence, concepts, and relations never
  appear in any KN export, and an owner-approved `owner_private` book reaches only the owner's
  exports.
- Scope boundary: A shared book-rights fixture that every export suite runs, and the filter calls
  it needs. Export features themselves stay with their groups.
- Data and artifact paths: `src/kn/books/rights.py`, `tests/books/`, and each export suite.
- Execution path: Load the fixture book as `local-only`, `owner_private`, and `redistributable`
  with a `permitted` policy, then run every existing export.
- Acceptance gates: Every existing export holds zero rows from the `local-only` book and counts
  them as excluded; the owner-approved case reaches only the owner audience; the export audit of
  each later export group reruns this fixture. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).
```

## Implementation and decisions

None of the three named export paths existed when the task started: the Obsidian export,
interchange package export, and analytics marts are still planned tasks. The work therefore
delivers the filter calls and the shared fixture those exports need, applies them to the
rights-filtered outputs that do exist, and adds the fixture to the later export tasks' gates.

- A book's evidence keeps its class (`local-only` or `redistributable`) as its rights statement.
  Changing it to the export audience would change evidence IDs whenever the owner changes a rights
  review, so the export decision reads the source's current review instead.
- `kn.evidence.ranking.Audience` gained `guarded` rights statements and `released` source IDs.
  A guarded statement is permitted only from a released source, whatever `rights` says. The
  default audience guards nothing, so existing selections and lineage views are unchanged.
  Canonical selection and the lineage view pass the evidence's source ID to `permits`, and
  lineage treats only an audience with no rights list and no guard as unrestricted.
- `kn.books.rights` adds `current_rights`, `reaches`, `reader_audience`, `named_audience`,
  `export_evidence`, and `export_proposals`. A reader audience guards both book classes and
  releases only the books whose current export audience reaches the reader, so a book an export
  does not know is withheld. The row filters count withheld evidence, documents, and proposal rows
  by kind.
- `kn lineage --permit` now builds a guarded audience with no released book. Before this change,
  `--permit local-only` would have shown `local-only` book evidence to a restricted audience.
- `tests/books/export_rights.py` stages the fixture book through `kn book import` under five
  reviews and provides `check_export`. The root `tests/conftest.py` registers it as a pytest plugin,
  so `book_rights_cases` is available to every export suite. Beyond the three cases the task
  named, the fixture adds `owner_private` without approval and `redistributable` with a
  `forbidden` policy. Both must reach no reader.
- The owner-approved case uses a `local-only` package with an `owner_private` policy and an owner
  export approval reference. The specification allows this owner opt-in, and the existing
  `export_audience` already gives it audience `owner`.

## Acceptance evidence

Status: accepted on 2026-12-08.

- `pytest tests/books/test_export_rights.py` passed 8 cases. The filter calls, canonical selection,
  and the lineage view each pass `check_export`. For every reader (`owner` and `shared`), the
  `local-only`, unapproved, and `redistributable`/`forbidden` books write zero rows and count each
  withheld row. The owner-approved book reaches only `owner`, and the `redistributable`/`permitted`
  book reaches both readers. An audience that knows no book releases none. The `local-only` book's
  exclusion counts cover all of its evidence, its documents with evidence, and every concept,
  entity, proposal, mapping, and relation row. The reviewed SKOS export of every `space.` scheme
  contains no book identifier.
- Removing the guard check from `Audience.permits` made 5 of the 8 cases fail. Restoring it made
  them pass again.
- `pytest tests/books tests/evidence tests/identity -m 'not integration and not heavy'` passed.
  `kn_db_test_env` followed by `pytest tests/books/test_archive_load.py -m integration` passed all
  four PostgreSQL cases.
- `make ci` passed: format, lint, typing, complexity, shell lint, documentation links, and
  spec-plan integrity, then 1,711 tests with 234 integration and heavy cases deselected.
  `make lint-md` passed.
- Later export gates: `obsidian-export-core`, `interchange-package-export`, `space-analytics-marts`,
  `microelectronics-comparison-marts`, and `inventree-write-export` require `check_export` to pass
  for their output. The `obsidian-export`, `data-interchange`, and `space-dashboards` audits rerun it.

## Handoff

The forward plan moved from 100 tasks (89 agent, 11 human) to 99 tasks (88 agent, 11 human).
`book-sources-implementation-audit` no longer has a `Requires` entry and is the priority agent task.
`book-sources` remains planned until that audit is accepted. The private owner deployment from
[record 0079](0079-book-sources-approve-book-source.md) needs no change. Its book is `local-only`
with policy `forbidden`, so every reader audience withholds it.
