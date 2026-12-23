# book-ocr 3.0.0 Re-pin

## Work contract

Direct request (2026-12-22). Pin [book-ocr 3.0.0](https://github.com/volod/book-ocr/releases/tag/v3.0.0),
whose identifiers are kn-ontology `3.0.0` content keys. Audit the specification and the plan's
`compact-keys` group against the published releases. Report any kn-ontology implementation issue, so
that kn-ontology and book-ocr are refactored first. Without one, refactor KN only.

Second instruction, same day: keep no historical backward-compatibility code or schemas. KN has no
release and no data to keep, and clean current code has priority.

## Implementation and decisions

- `pyproject.toml` and `uv.lock` pin book-ocr `v3.0.0` (`34ae664`), which brings kn-ontology `v3.0.0`
  (`9f34ba2`) and one new package, `anyascii`, into the `dev` extra. The runtime still imports
  neither.
- `kn.books.contract` pins the twelve published contract digests and the key registry digest, and
  states the formats of the three book-ocr key kinds. The template pins the new schema and lists the
  two identity members.
- `kn.books.members` takes the member checks out of `kn.books.package`. `kn.books.history` verifies
  the publication history and its segmentation descriptors, and holds the corpus to the current
  publications. The book check now covers the citation and the identity members.
- Locators name a document by its `book` key. SKOS concepts are read from `urn:book-ocr:ontology:<key>`.
- KN reads package schema `3.0.0` only. Both upstream releases state that they ship no migration
  tool, crosswalk, or reader of earlier records, and book-ocr's consumer check asks KN to accept
  `3.0.0` only. A reader of `2.0.0` in KN alone would keep a format that nothing writes.

### Removal of historical formats

| Removed | Now |
| --- | --- |
| Archive reader for version 1 capture metadata, with a null `decoded_size` | Version 2 only; `decoded_size` is required in the metadata and the fetch ledger. The two version 1 captures left the `committed-v1` fixture. |
| Identity events without a match trace or an attribute's source record, and review matches without their observation | Each is required; `event.schema.json` is generated again. |
| Book profiles that name the package reader function as their parser | Only the package adapter is accepted. |
| Interchange upgrade chain, export to an older version, `contracts/interchange/upgrades/`, and their fixtures (third instruction, same day) | An older package is refused with `refuse an older version`. The specification promises no upgrade steps, before or after release. |
| `kn.domains.space.satcom.validation`, a compatibility import | Deleted; its one test imports the module it named. |

Optional members that carry present meaning stay: a scalar field without set items, a version
without a parent link, and a merge without a shared identifier. The contract diff, the version-bump
gate, and the counterpart schema comparison in `kn.interchange.evolution` also stay, because they
do not read an earlier KN format. So does the acceptance of a newer minor package.

The specification now states the rule for the development phase. The identifier design and the
`compact-keys` tasks lose their historical codecs, crosswalk, migration tool, migration bindings,
interchange upgrade step, and legacy command input. A 64-hex key is refused after the switch.

### Audit of kn-ontology 3.0.0

No issue blocks KN. A prototype registry extended the core and book-ocr registries with a
staged-fetch kind, an evidence kind with layout T, and a claim kind. It covered KN field IDs, a
`kn:` UUIDv7, a fetch reference union, a self-reference, and `NUMERIC(38,18)` decimals. It verified
as a superset of the book package's snapshot. The two 38-digit decimals of record 0124 kept
different keys at context precisions 6, 28 and 60. A reference of the wrong kind was refused. One
process derived about 31,000 evidence keys and 65,000 claim keys a second.

| ID | Severity | Finding | Disposition |
| --- | --- | --- | --- |
| BO3-01 | minor | `kn_ontology.keys.key_pattern` covers the core kinds only. It raises `KeyError` for an extension's label, and `KeySpace` has no such method. book-ocr has its own copy of the rule. | Upstream improvement, reported to the owner. KN's contract compiler generates its patterns from the registry in `compact-key-contract`. |
| BO3-02 | minor | No recipe type validates an archive UUIDv5. `opaque` accepts UUIDv7 only, and a string alternative gives another spelling another key. | Stated in the [identifier design](../../design/identifiers.md#kn-kinds-and-recipes); `compact-key-contract` validates the form and has a gate for it. |
| BO3-03 | minor | A package carries only the registry digest, and book-ocr publishes no snapshot manifest file. | `compact-key-contract` keeps the reviewed manifest in KN's resources. A published file is an upstream improvement, reported to the owner. |
| BO3-04 | minor | kn-ontology's `docs/design/identifiers.md` still says that a release ships a migration tool and the crosswalk format, against its specification and release notes. | Upstream documentation, reported to the owner. |

### Audit of the KN specification and plan

| ID | Severity | Finding | Disposition |
| --- | --- | --- | --- |
| BO3-05 | major | The identifier design and `compact-key-adoption` relied on kn-ontology and book-ocr migration tools that do not exist. | Fixed: no migration is planned, for books or for KN's own identifiers. |
| BO3-06 | major | The design, `compact-key-contract`, and `compact-key-adoption` required readers and frozen fixtures for package schemas `2.0.0` and `2.1.0`. | Fixed: other versions are refused, and the owner writes the package again. |
| BO3-07 | major | `compact-key-adoption` held the re-pin, behind four unfinished tasks. | Fixed: the re-pin is done here and removed from both tasks. |
| BO3-08 | minor | The design named a registered key of the source for the book scheme namespace, but no upstream kind names a source. | Fixed: it is a KN kind in `compact-key-adoption`. |
| BO3-09 | minor | KN accepts a well-formed book key that does not derive from its fields. | Known limitation; `compact-key-contract` gains the check and its gate. |

The other tasks of the group do not depend on the release and are unchanged.

## Acceptance evidence

Status: accepted on 2026-12-22.

| Check | Result |
| --- | --- |
| Book tests with the new pins and the old reader | 51 failed, 12 passed, 8 errors: the reader had to change |
| `make ci` | Passed on the final tree; 2,603 unit tests |
| `pytest -m "integration or heavy"` | 311 passed, 1 failed, 25 skipped. The skipped tests need the InvenTree test stack or another local tool. Run before the interchange upgrade chain was removed |
| Interchange, exchange, rebuild, and book database tests after that removal | 26 passed |
| Release fixture, archived import, replay, and rebuild | 5 documents, 53 evidence rows, 7 relation review items, as with `v1.0.0` |
| Whole recovered book at `3.0.0`, staged import, read only | 827 documents, 13,417 evidence spans, no document without evidence, no refused locator, 2.7 s, 479 MiB; the repeat is `not_modified` in 1.0 s |
| Local raw archive under the version 2 reader | 24 batches and 89 captures verify |
| Lineage golden | Only the match trace is new; rows and outcomes are the same |

The failed test is `test_postgresql_submit_cost_stays_flat`, a timing ratio with a limit of 2. It is
not caused by this change: alone and in turns, the current tree gave 3.13 and 1.21, and the
commit before it (`a47e3bd`) gave 1.63 and 2.87. The test stays open as unstable on this host.

New regressions cover unsound histories, packages of other releases, members of another book, other
capture metadata versions, a parser that is not the package adapter, and identity events without
their record, trace, or review inputs.

## Handoff

The plan keeps 164 tasks (142 agent, 22 human). `compact-key-contract` still requires only
`exact-decimal-key-input`. The affected capabilities are `book-sources`,
`data-contracts`, `data-interchange`, `object-identity`, and `raw-archive`.

The owner-approved source of
[record 0079](0079-book-sources-approve-book-source.md) stays on its own checkout, database, and
archive with its `2.0.0` package. Moving it needs a `3.0.0` package from its recovery run and the
owner's enabled decision for the updated profile.
