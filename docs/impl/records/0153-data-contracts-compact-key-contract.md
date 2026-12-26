# Compact key contract

## Work contract

```markdown
#### compact-key-contract

Every content-derived key is 64 characters of text that does not show its kind. Modules validate it
with at least 15 separate patterns. Keys are derived from whatever columns a record has, so a new or
renamed column changes them. Foreign keys compare these wide text values.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The published kn-ontology `v3.1.0`, which book-ocr `v3.1.0` and KN's development
  dependency already pin. [Record 0126](records/0126-adhoc-book-ocr-v3-1-repin.md) checked its
  `archive` recipe type with KN archive IDs, and its registry with KN kinds over the book-ocr
  manifest. The [identifier design](../design/identifiers.md) and
  [record 0124](records/0124-adhoc-compact-key-study.md). Use ODCS-native physical types and string
  formats where they suffice. A new KN extension family needs a specification amendment first.
- User-visible outcome: Contracts and the compiler state identity explicitly:
  - Every key, digest and identifier column declares one role from the identifier design: content
    key, operation key, opaque ID, archive identity, version digest, integrity digest, hash link,
    journal event identity, logical or source-native ID.
  - Every content key has a registered KN kind with an explicit recipe of `kn.fieldId` values and a
    layout.
  - The compiler generates the storage profile: `uuid`, `bytea` of 32, JSON Schema patterns, a named
    Avro `fixed` of 16, Pydantic key types and Elasticsearch `keyword`.
  - It also generates the definite kind, version and variant checks, a non-deferrable unique
    constraint for `ON CONFLICT`, and a foreign key for each reference within one contract unless a
    recorded reason exempts it.
- Scope boundary: kn-ontology `v3.1.0` as a runtime dependency, KN's registry extension with
  field-to-member mappings, role declarations on the registered contracts, compiler support, and
  kn-ontology's types in place of the parallel 64-hex patterns. The extension composes over
  book-ocr's kinds, read from a reviewed copy of its published `registry/key-registry.json` in KN's
  resources by the pinned digest, because the runtime never imports book-ocr and a package carries
  only the digest. The book import then derives every document, part and publication key it
  verifies, in place of the key patterns in `src/kn/books/contract.py`. Patterns come from
  kn-ontology's `key_pattern` over KN's merged registry. Also the staged-fetch kind, the `archive`
  recipe type for archive IDs in key input, and typed association tables or declared nested
  references for keys now held in free JSON. KN calls kn-ontology's key module and does not
  reimplement it. Existing inventoried derivations stay as explicit transitional allowances.
  Physical types and producers change in `compact-key-adoption`. Source-native IDs, including
  qualified book-ocr IDs and `urn:sha256:` origins, archive layout and book-ocr pins are out of
  scope.
- Data and artifact paths: `pyproject.toml`, `uv.lock`, `src/kn/`, `src/kn/contracts/`,
  `src/kn/contracts/resources/`, `contracts/`, `generated/contracts/`, `tests/contracts/`,
  `tests/books/`.
- Execution path: Classify every column in the record's contract scan and write each KN recipe. Add
  failing compiler fixtures for each role, each generated check with its null case, each foreign
  key, and a planted new column that must not change a key. Add a book package whose document key
  does not derive from its text, and an archive fetch ID in upper case. Then route every content-key
  derivation and 64-hex check through kn-ontology.
- Acceptance gates: The dependency set resolves to one kn-ontology, and the vendored book-ocr
  manifest has the digest that `KEY_REGISTRY_SHA256` pins. The book package with the underivable key
  is refused before staging, and the fixture package still imports. The upper-case fetch ID is
  refused by its recipe's `archive` type. kn-ontology validates KN's registry extension, and
  every `kn.fieldId` binding is complete and unique. A generated check refuses a non-RFC variant
  whose version extraction is null, and an optional key column accepts NULL. A new descriptive
  column leaves every key unchanged. Lint names any column without a role or kind, any reference
  without a foreign key or a recorded reason, and any key derivation that is neither in kn-ontology
  nor an inventoried transitional allowance. `kn contract compile --check` and `make ci` pass.
- Documentation target: [Data contracts](current/data-contracts.md).
```

The work started from revision `96a23e5`. No `Requires` task was open. kn-ontology `v3.1.0`
resolves, and the published book-ocr manifest has the SHA-256 that `KEY_REGISTRY_SHA256` pins.

## Failure cases

- Order and time:
  - A record that embeds another key is derived after it, and a layout T key follows the day of its
    identifying instant, never the clock: `tests/keys/test_kinds.py`.
  - A new descriptive column, in any position, leaves every key unchanged: `tests/contracts/test_key_profile.py`.
  - An optional member that is absent and one that is null give one key: `tests/keys/test_kinds.py`.
- Recovery:
  - A package with an underivable key is refused before anything is staged, so a repaired package
    imports into the same clean directory: `tests/books/test_derived_keys.py`.
  - `kn contract compile --check` changes no file when it refuses.
- Bad input:
  - A document, part or publication key with the right form that does not derive from its record:
    `tests/books/test_derived_keys.py`.
  - An archive fetch ID in upper case, of another UUID version or of another variant, and a key of
    another kind in a fetch reference: `tests/keys/test_kinds.py`.
  - A vendored manifest or a KN registry whose digest differs from its pin: `tests/keys/test_registry.py`.
  - A recipe bound to an unknown field, to one field twice, to a field of another table, or to a field
    with other presence: `tests/keys/test_bindings.py`.
  - A column without a role, a key without a kind, a reference without a foreign key or a reason, JSON
    without nested declarations, and a physical type that contradicts its role:
    `tests/contracts/test_key_roles.py`.
  - A stored UUID with a non-RFC variant, of another kind or version, a short digest, and NULL in a
    required and in an optional column: `tests/integration/test_contract_compiler.py`.
  - A new hash call or hexadecimal key pattern outside the inventory, and an inventory entry that
    names no code: `tests/quality/test_key_derivations.py`.
- Scale: the registry replays its vectors once per process. The role check is linear in columns. A book
  history is derived in one pass, in dependency order.

## Implementation and decisions

The [key reference](../current/data-contracts/keys.md) describes the result. The decisions behind it:

- `[tool.uv.sources]` names kn-ontology by `rev = "v3.1.0"`, as book-ocr does, so the lock has one
  source. A `tag` gave a second source for the same commit.
- `kn.key` and `kn.nestedKeys` are new extension families, so the specification table names them. ODCS
  `physicalType` carries the native type, because the standard already has it.
- The registered contracts set no `physicalType`. Their SQL, structure and column types are byte for
  byte the same as before, and only `compact-key-adoption` changes them. The native forms are proved
  on a small contract that uses the identity of the evidence contract, so KN's own recipes apply.
- One rule, `owned_keys`, tells a table's own key from a reference. Lint, the unique constraint and the
  recipe check share it. A first version asked only for the kind, and the compiler then gave
  `claims.supersedes` a unique constraint, which would have refused two corrections of one claim.
- A partial unique index does not make a key unique, so `relation_key` and `fact_key` state `repeats`.
- Roles are checked on the source document, before compilation, so `kn contract lint` names the column.
- The recipes describe what a record states and leave out what another member already fixes. They do
  not copy the column sets that `Record.key` hashes today.
- Observations of the space model use layout P, because element sets and space weather go back before
  1970, which layout T refuses.
- `kn.review.model.digest` and `kn.interchange.ledger.keys.digest` now call kn-ontology's
  `version_digest`. It gave the same digest for tuples, floats, large integers, lone surrogates and
  characters outside the basic plane, so no stored value changed.
- The book reader derives the keys after the chain check, so an unsound history keeps its earlier reason.
- The inventory counts hashes for each function, so a second hash in a listed function is also reported.
- Installed contract digests changed with the declarations. A development database from an earlier commit
  therefore needs `KN_ENVIRONMENT=development make db-rebuild`, as after every contract edit.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: the [identifier design](../../design/identifiers.md) asks for the registry snapshot digest beside the installed contracts, and for a refused rebuild under another snapshot. Neither task named it. `KN_REGISTRY_SHA256` exists, but `system.installed_contracts` does not store it. Affects `data-contracts` | New acceptance check on `compact-key-adoption`, which owns the stored keys |
| D-2: `interchange.bindings.kn_id` and `interchange.receipts.kn_id` hold an empty string for a parameter template, which a `uuid` column cannot store. Affects `data-interchange` | New acceptance check on `compact-key-adoption` |
| D-3: `claim_key` in the exchange ledger holds a source record ID, or a digest of a counterpart object or of a plan, where no claim exists (`kn.interchange.inventree.export.place._binding`, `prepare._session`). Affects `data-interchange` | Part of `compact-key-adoption`, whose scope already changes claim provenance. The column declares the kinds `claim`, `srcrecord`, `xobject` and `xplan` |
| D-4: `fetch_id` and `archive_record_id` in identity events are unchecked text (`Version` and `Seen` in `src/kn/identity/model.py`), so a wrong spelling enters the journal. Affects `object-identity` | New acceptance check on `compact-key-adoption` |
| D-5: `review_items` in `kn.interchange.inventree.export.review` derives the candidate of an exchange conflict without its counterpart. InvenTree keys are small integers, so one KN object in conflict on two instances can give one review item. Found by the task review. Affects `data-interchange` | The registered `xcandidate` recipe includes the counterpart. New acceptance check on `compact-key-adoption`, which replaces the derivation |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| One kn-ontology, and the vendored manifest has the pinned digest | `test_the_lock_resolves_to_one_kn_ontology`, `test_the_vendored_manifest_is_the_one_the_producer_publishes` and `test_a_changed_manifest_is_refused` |
| A package with an underivable key is refused before staging, and the fixture package imports | `test_a_document_key_that_does_not_derive_from_its_text_is_refused` then imports the unchanged copy into the same directory. With the part, revision or publication check off in a copy, only the tests of that check fail |
| An upper-case fetch ID is refused by the `archive` type | `test_only_the_archive_spelling_of_a_fetch_id_is_key_input` |
| kn-ontology validates the extension, and each `kn.fieldId` binding is complete and unique | `test_the_key_space_extends_every_producer_kind`, `test_a_second_derivation_gives_every_vector`, `test_every_registered_recipe_is_bound_to_the_registered_contracts`, `test_every_member_of_one_recipe_names_another_field` and `test_a_wrong_binding_is_named` |
| A generated check refuses a non-RFC variant, and an optional key accepts NULL | `test_generated_key_checks_are_definite_for_every_value` on PostgreSQL. `test_a_generated_unique_key_arbitrates_on_conflict` covers `ON CONFLICT` |
| A new descriptive column leaves every key unchanged | `test_a_new_descriptive_column_leaves_every_key_unchanged` |
| Lint names a missing role, kind, foreign key or reason, and an unlisted derivation | `tests/contracts/test_key_roles.py`, `tests/contracts/test_nested_keys.py` and `tests/quality/test_key_derivations.py` |
| `kn contract compile --check` and `make ci` pass | `make contract-check` gives no finding, and `make ci` passes with 3,886 unit tests |

`make ci-task` passed on the final tree. The shared contract changes widened it to the full suite: 3,886
unit tests, 341 database tests, the isolated recovery history, the Jena check and 25 InvenTree adapter
tests on the pinned disposable stack. The last run reused the recorded full-suite pass, because only
documentation changed after it.

The database tests ran on a separate PostgreSQL with its own `DATA_DIR`. The development database on
this computer has the 12 contract digests of `96a23e5`, so `kn db upgrade` and `kn db verify` refuse
it with `E_INPUT` until it is rebuilt. It holds only the source catalogue seed and the installed
contract markers.

Not run: `make ci-release` and the other `heavy` tests, because no gate of this task names them.

## Task review

Reviewer: a fresh subagent, model `claude-opus-5-6`, on the uncommitted tree over `96a23e5`. It did not
read the task records before its first verdict. First verdict: fail, with four major and four minor
findings.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | major | Keys inside JSON were undeclared or declared absent: the key of a decision target, and the KN ID in an exchange value | Fixed, starting from failing cases. A test computes the kinds of a target from the reviewable datasets |
| R-2 | major | Lint accepted a nested key with an invented kind, with no kind, or with a kind on a KN ID, and nested keys on an integer column | Fixed, starting from five failing cases: nested keys use the rule of `kn.key` |
| R-3 | major | Part numbers and cited evidence had no role | Fixed. Lint now knows these names, and a review of every text column added `actor`, `reviewer`, `curator`, `resource`, `namespace`, terminology references and source codes |
| R-4 | major | The `xcandidate` recipe left out the counterpart, so one native ID on two instances gave one key | Fixed, starting from a failing case, with new vectors and a new registry pin. See D-5 |
| R-5 | minor | No test failed when only the part check or only the revision check of a book was off | Fixed with two packages whose later keys are derived again |
| R-6 | minor | No test failed when the registry stopped checking the bindings | Fixed |
| R-7 | minor | The derivation inventory missed a shortened digest read by name, `name_digest`, dotted imports, `content_digest` and a mixed-case pattern | Fixed, starting from six failing cases |
| R-8 | minor | No test compared the kinds of nested keys | Fixed with R-1 and R-2 |
| R-9 | minor | First recheck: `/decision_ref` in an identity event was undeclared | Fixed, starting from a failing case |
| R-10 | minor | First recheck: a source version falls back to the fetch ID, and its column had no role | Fixed, starting from a failing case |
| R-11 | minor | Second recheck: the version in a match trace has the same fallback and was undeclared | Fixed for the whole class: every identifier in the event models is declared, and a test names the remaining prose |
| R-12 | minor | Third recheck: the list of prose hid values that can be a KN ID, such as a compared manufacturer, and matched only the last part of a path | Fixed after the last allowed recheck: the paths are declared, the list has full paths, and the key reference names the two embedded documents |

The three rechecks each gave the verdict pass. No finding is open.

## Handoff

No work remains in this task. `compact-key-adoption` takes the five findings above.

Plan: `compact-key-contract` removed from `compact-keys` and from the `Requires` of
`compact-key-adoption`. No task was added. Before: 167 tasks, 145 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=130, HUMAN-GATED=13, RUN NEEDED=15. After: 166 tasks, 144 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=129, HUMAN-GATED=13, RUN NEEDED=15. Priority agent task: `compact-key-adoption`.

Registry: `data-contracts` keeps its status `planned`, because its other tasks are open.
