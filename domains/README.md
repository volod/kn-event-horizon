# Domain Packages

The knowledge domain packages are `space`, `gdelt`, `microelectronics`, `roboai` (AI and robotics),
and `distedge` (SIGINT-related RF sensing and big data on distributed edge devices).
[`fixture/`](fixture/snapshot.yaml) holds the synthetic ingestion adapter and profile used by the
[engine acceptance tests](../docs/impl/current/ingestion-engine.md#verification). The
[specification](../docs/design/spec.md#repository-layout) defines the full package layout. Each
package holds proposals, and the first three also hold a reviewed semantic seed file and a reviewed
source catalogue seed file. `roboai` and `distedge` hold proposals only until the planned
[domain seed import](../docs/impl/plan.md#domain-seed-import) reviews them.

## Seed proposals

`<domain>/seeds/proposals/<workbook>/` holds a lossless JSON conversion of one proposal workbook
that the project owner supplied. Each workbook directory contains:

- `workbook.json`: the source workbook name, its SHA-256, the conversion rules, and one entry per
  sheet with the output file, its SHA-256, and its record count.
- One `<sheet>.json` per sheet. Table sheets use format `kn.seed-proposal.table`, with `title`,
  `notes`, `header_row`, `columns` (key, original label, and spreadsheet column), and `records`
  (`source_row` plus `values`). README sheets use format `kn.seed-proposal.notes`, with `rows` of
  raw cells keyed by spreadsheet column.

Conversion rules: cell text is verbatim, empty cells are `null`, numeric cells are JSON numbers, and
codes such as CAMEO `01` stay strings. Formulas were never evaluated. Formula cells keep their
cached value, and the formula text is recorded under `formulas_not_evaluated`. Non-ASCII characters
are escaped, so the files are ASCII. Every non-empty workbook cell was checked against the JSON. The
[seed reconciliation guide](../docs/impl/current/ontology-taxonomy/seeds.md) describes how KN
accounts for the proposal rows.

## Authored proposals

`space/seeds/proposals/mission_engineering_v1/` and `current_space_technology_v1/` extend the
converted space proposals with the
[mission engineering vocabulary](../docs/design/domains/space-engineering.md) and
[current space technology](../docs/design/domains/space-technology.md). Both are part of the
reviewed space seed. The first follows an older reference for structure only; the second adds what
that reference lacks. Its links to other schemes are in `space/seeds/crosswalk.json`.

`roboai/seeds/proposals/` and `distedge/seeds/proposals/` each hold `ontology_and_tags_v1/` and
`data_sources_v1/`. No owner workbook exists for them: a coding agent authored them as JSON at the
owner's request, without fetching any source. They use the same sheet formats and the same
`workbook.json` file name, so the manifest test covers them, but the manifest format is
`kn.seed-proposal.authored`. It records the authoring method, date, basis, and
[task record](../docs/impl/records/0082-adhoc-roboai-distedge-domains.md) instead of a workbook
name and digest, and each sheet's `source` names its proposal set instead of a workbook. Row
locators are stable authored rows: header row 1, records from row 2.

To change an authored sheet, edit its JSON and update that sheet's `sha256` and count in
`workbook.json`. Every authored row is an unverified proposal, exactly like a converted one. The
domain design pages describe the sheets: [AI and robotics](../docs/design/domains/roboai.md) and
[distributed edge](../docs/design/domains/distedge.md).

## Status of the data

Every proposal file has `"status": "unreviewed_proposal"`. These are inputs to the seed import, not facts
and not official taxonomies:

- Tagging examples, templates, and hypothetical rows are test fixtures only.
- Concepts that name an official standard stay unverified until they are checked against the
  official publication.
- Source rows are candidates. No source is enabled because a row exists.
- Identifiers such as `S01` or `APP.*` repeat across domains with different meanings, so the import
  qualifies every identifier with its domain and scheme. The authored proposals use distinct local
  prefixes, and the import still qualifies them.
- The `distedge` content-boundary sheet lists content classes that intake refuses. No proposal row
  authorizes collecting signals, communications content, or emitter identities or locations.

The [ontology and taxonomy](../docs/design/spec.md#ontology-and-taxonomy) and
[source management](../docs/design/spec.md#source-management) sections define how these files
become reviewed seed data.

The repository test suite checks each proposal directory against its manifest, including the set
of sheet files, SHA-256 digests, proposal status, and row counts. This check covers the converted
and authored JSON. Verification against an official vocabulary remains a separate review.

## Reviewed semantic content

`<domain>/seeds/semantic.json` links to the packaged reviewed snapshot and term provenance.
`make seed-import` stages a new conversion and all-row reconciliation under
`$DATA_DIR/seed-import/<run-id>/`; `make seed-check` compares it with the reviewed files and example
fixture. Both read `space`, `gdelt` and `microelectronics`; `roboai` and `distedge` join with their
import. Rebuilds load only these reviewed files. Each `<domain>/seeds/verification.json` records
publication evidence or a local-vocabulary decision. Four schemes or scoped subsets verify;
twenty-six schemes remain unverified with reasons. Examples remain fixtures only. See the
[seed reference](../docs/impl/current/ontology-taxonomy/seeds.md) for review, identifiers, unmapped
rows and verification.

## Reviewed source catalogue

`<domain>/seeds/sources.json` links to the packaged reviewed source snapshot. The three
converted source sheets contribute 119 unverified candidates to the
[source catalogue](../docs/impl/current/source-management.md) on rebuild. Each seed preserves
the original worksheet row and cell values. The 35 `roboai` and 35 `distedge` candidate rows join
the catalogue only through the reviewed domain seed import.
