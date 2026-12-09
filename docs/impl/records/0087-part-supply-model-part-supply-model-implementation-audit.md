# Part and supply model implementation audit

## Work contract

```text
#### part-supply-model-implementation-audit

The supply model is shared by the microelectronics domain and the InvenTree exchange, so a missing
field or a wrong key would spread into both.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group, including the [supply
  contracts](current/part-supply-model.md#storage-contract), and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The domain and exchange groups extend a verified supply model. The audit
  record gives every check a result and every finding a disposition. The current-state page lists
  known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: coverage matrix completeness, with every vendor field mapped, raw-only, or
  excluded with a reason; MPN normalization and manufacturer aliases; supplier SKU, packaging, and
  pack quantity; price breaks with currency and observation time; lifecycle and availability states;
  parameter units and qualifiers; extension by a domain without redefinition; mapping to the
  interchange contract and InvenTree resources. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `contracts/core/supply/`, `src/kn/supply/`, `tests/supply/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Load
  MPNs that differ only in case, punctuation, or a packaging suffix, a price break in a second
  currency, and a vendor field missing from the coverage matrix.
- Acceptance gates: The coverage test fails on any unlisted vendor field. MPN variants resolve as
  the identity rules require. A domain contract that redefines a supply field is refused. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/part-supply-model.md` listed in the [areas
  index](current.md#areas).
```

## Findings

Every fixed defect began with a failing test. The failing JUnit reports are in the evidence
directory. The probes resolved MPN, SKU and organization-name variants through
`kn.identity.matching.resolve` with the checked-in match profiles, uncalibrated and calibrated.

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| SMA-01 | major | `lm358dr`, ` LM358DR ` and fullwidth `LM358DR` against a known `LM358DR` of the same manufacturer were `mint` (route `no_match`), calibrated or not. The profile blocked on the `mpn-v1` MPN, but its `exact` comparator scored the original text, so the discriminating MPN disagreed. The supply contract's unique `(manufacturer_kn_id, mpn_normalized)` index and `ManufacturerPart.identity` treat them as one part, so the second object's projection would fail its write. The microelectronics loaders and the InvenTree exchange would mint duplicate parts. | Object identity profile, shared with supply. Fixed: `identity.manufacturer_part` `1.1.0` compares `part.mpn` with `normalized_exact`, and the contract's `kn.identity` copy matches. `test_an_mpn_that_differs_only_in_case_or_blanks_is_the_same_part` (4 cases: `review` uncalibrated, `link` calibrated). |
| SMA-02 | major | A known supplier and SKU that names another orderable variant was `mint`. A record with supplier and SKU but no variant was also `mint`, even calibrated. `identity.supplier_offer` blocked on supplier, SKU and variant, while the contract's unique key is `(supplier_kn_id, sku)`, so the second offer's projection would collide. The SKU was a weak, non-discriminating attribute, although the specification calls a distributor product ID source-qualified. | Object identity profile, shared with supply. Fixed: `identity.supplier_offer` `1.1.0` blocks on supplier plus SKU, and the SKU is a source-qualified discriminator with the MPN's weights. The other variant goes to review, and a missing variant links when calibrated. `test_a_supplier_sku_that_names_another_variant_is_reviewed_never_minted`, `test_a_supplier_sku_without_its_variant_reaches_the_known_offer`, and `test_every_unique_key_of_an_identity_table_is_a_blocking_key`, which failed on `supplier_offers_sku_idx`. |
| SMA-03 | minor | The supply contract repeats each profile's attributes in `kn.identity`. Nothing compared the copy with the profile files, so a profile change could leave the contract stale, as SMA-01 would have. | Supply. Fixed: `test_the_contract_declares_the_attributes_of_its_match_profile`. With the old `exact` comparator restored in the contract alone, it fails on `manufacturer_parts` (`contract-copy-red.xml`). |
| SMA-04 | minor | No function could tell that a native field a vendor delivered was missing from the matrix. The coverage checks validate only the fields that the matrix lists. The review kit and every crawler need this check for the specification's rule that nothing a vendor delivers is dropped without a reason. | Supply. Fixed: `kn.supply.coverage.unclassified(coverage, channel_id, delivered)`, with `.*` entries covering their prefix. `test_a_delivered_vendor_field_missing_from_the_matrix_fails` and `test_a_blocked_or_unknown_channel_classifies_nothing` (`coverage-red.xml`: import error before the function existed). |
| SMA-05 | minor | A `param.supply_v_min_max` reading with minimum 5 V and maximum 3 V, and readings with a typical value outside its limits, were stored. Comparison and selection would carry an impossible range. | Supply. Fixed: `ParameterObservation` refuses stated numbers out of the order minimum, typical, maximum. `test_a_reading_whose_numbers_are_out_of_order_is_refused` (3 cases). |
| SMA-06 | minor | A price break or stock reading with quantity `2**63` or `10**30` passed the typed rows. The columns are `BIGINT`, so the batch would fail at write time instead of at validation. | Supply. Fixed: `Count` and `PositiveCount` are bounded by `INTEGER_MAX`. `test_a_quantity_beyond_the_stored_integer_range_is_refused` (2 cases). |
| SMA-07 | minor | A `LifecycleDeclaration` with assertion type `derived` or `observed` was accepted. The specification makes declared lifecycle status a cited claim, so a status KN derived from stock or silence could have been selected. | Supply. Fixed: lifecycle rows admit `declared` or `reported` only. `test_a_lifecycle_status_is_a_cited_declaration_or_report` (4 cases). |
| SMA-08 | major | `STMICROELECTRONICS NV`, `STMicroelectronics`, and `ST Microelectronics` against a known `STMicroelectronics N.V.` were each `mint`. `legal-name-v1` keeps `n v` and `nv` as tokens, and aliases and brands are not blocking keys. Each channel spelling of a manufacturer becomes a new organization, and its parts become new manufacturer parts, the duplicate that SMA-01 guards against for one manufacturer. No source writes supply rows yet. | Object identity. Scheduled bug: [`manufacturer-name-resolution`](../plan.md#manufacturer-name-resolution), required by `supply-crawler-digikey` and through it by every later crawler. A new normalizer version and alias blocking are more than an audit fix. |
| SMA-09 | minor | Coverage showed refusal rules with no test: compliance shape rules, trade one-value, self-control, stock arrival date, notice identifier and kind, the value-shape rules of a parameter row, and the comparison's unit difference. No test labelled a price series, and record 0086's self-control claim had no test. | Supply tests. Fixed: `tests/supply/test_row_rules.py` (14 cases), with a second-currency price series. `kn.supply` line and branch coverage rose from 95% to 97%; `store.py` is covered by the PostgreSQL suite. |
| SMA-10 | minor | The specification's evaluation item "an interchange round trip preserves every mapped supply field" was in no acceptance gate. `interchange-package-import` named objects, KN IDs and values of a fixture domain only. | Data interchange. Scheduled feature: its gate now names every mapped field of one row of each supply table from `tests/supply/fixtures.py`. |
| SMA-11 | minor | `LM358-DR`, `LM358 DR` and `LM358.DR` mint a part beside `LM358DR`, and `LM358DR` mints beside `LM358D` unless the mapping states the base MPN and `part.packaging_suffix: R`. | Supply. Accepted: the exact MPN governs identity, and folding punctuation or guessing suffixes could merge distinct parts. Listed under [known limitations](../current/part-supply-model.md#known-limitations). It reopens when a channel sample rewrites MPN punctuation. |
| SMA-12 | minor | PostgreSQL accepts any assertion type in the four declaration tables. Only the typed rows refuse a derived origin, lifecycle or control row. | Supply. Accepted: `kn.supply.store.write` takes typed rows and is the only writer. Listed under known limitations. A second writer reopens it. |
| SMA-13 | minor | The records index said "Next unused sequence is `0086`" while record 0086 existed. | Planning records. Fixed: the index lists 0087 and names `0088`. |

No finding is a `blocker`. SMA-08 adds one plan task. SMA-10 adds a gate to an existing task.

## Specification conformance

Each clause of [Part and supply model](../../design/spec.md#part-and-supply-model) and the test
that names it. Test files are under `tests/supply/` unless the path says otherwise.

| Clause | Test |
| --- | --- |
| Classes: organization roles, family, model, manufacturer part, orderable variant, supplier offer, document reference, substitute relations | `test_contract.py::test_one_fixture_row_per_table_uses_exactly_the_contract_columns`, `test_typed_vocabularies_equal_the_contract_enums`, and `test_coverage.py::test_identity_profile_fields_are_matrix_fields` (seven profiles) |
| Domains extend the classes and never redefine them | `test_contract.py::test_a_domain_contract_extends_supply_and_never_redefines_it`, `test_no_registered_contract_redefines_a_supply_field`, `test_parameters.py::test_a_domain_adds_parameters_and_never_redefines_one`; the registry also refuses a repeated field ID (`kn.contracts.registry.validate_registry`) |
| Vendor information coverage table: every group | `test_coverage.py::test_every_specification_group_is_in_the_matrix_with_its_exact_content` |
| Coverage matrix maps every group or records an exclusion | `test_coverage.py::test_checked_in_matrix_is_complete`, `test_coverage_rules.py::test_an_unclassified_group_item_is_refused` |
| Every native field a source delivers is mapped, raw-only or excluded with a reason | `test_coverage_rules.py::test_a_channel_field_needs_exactly_one_classification`, and `test_coverage.py::test_a_delivered_vendor_field_missing_from_the_matrix_fails` (SMA-04) |
| Prices, stock and lead times are observations that never overwrite and are not current past freshness | `test_gates.py::test_stock_observations_form_a_time_series_with_stale_labels`, `test_row_rules.py::test_a_price_break_in_a_second_currency_is_its_own_series`, and `tests/integration/test_supply.py::test_stock_readings_accumulate_as_a_series` |
| Declared lifecycle is a cited claim separate from identity lifecycle | `test_gates.py::test_a_lifecycle_status_is_a_cited_declaration_or_report` (SMA-07); lifecycle rows live in `supply`, identity states in `identity` |
| Origin and trade classification cited per jurisdiction and never inferred | `test_gates.py::test_origin_is_declared_per_jurisdiction_and_never_inferred_from_headquarters`, `test_row_rules.py` trade cases |
| Parameters use the dictionary and observation model; comparison only under rules | `test_parameters.py` (all), `test_row_rules.py::test_observations_in_different_units_are_not_compared` |
| Substitutes are relations with their declaring source and never merge | `test_gates.py::test_a_substitute_relates_two_parts_and_never_merges_them` |
| Documents and media are link-and-hash references | `test_row_rules.py::test_a_notice_states_its_identifier_and_kind_together`, the `media_references` and `document_references` licence policy in `test_contract.py` |
| Boundary: no pricing engine, quoting, purchasing, stock control or BOM costing | Holds by construction: `kn.supply` has no such function, and the matrix excludes quote, account-pricing and reeling-fee natives with reasons |
| Boundary: no distributor scraping; licence limits through `kn.licensePolicy` | The price, stock, lead-time, document and media tables declare `supply.source-terms-v1` with export not allowed (`test_contract.py`); crawlers are later tasks |
| Evaluation: a test fails when a group has neither field IDs nor an exclusion | `test_coverage_rules.py::test_an_unclassified_group_item_is_refused` |
| Evaluation: one MPN from two manufacturers is two parts | `test_gates.py::test_one_mpn_from_two_manufacturers_is_two_parts`, `tests/integration/test_supply.py::test_one_mpn_from_two_manufacturers_is_two_parts`, and the identity match case |
| Evaluation: packaging variants are one part, two variants, two offers, counted once | `test_gates.py::test_packaging_variants_are_one_part_two_variants_and_two_offers`, `tests/integration/test_supply.py::test_packaging_variants_count_one_part` |
| Evaluation: a price break without quantity, currency or observed time is rejected | `test_gates.py` (typed rows), `test_contract.py::test_the_wire_schema_also_rejects_an_incomplete_price_break`, `tests/integration/test_supply.py::test_a_price_break_without_its_required_parts_is_refused` |
| Evaluation: stock observations form a time series with stale labels | As above |
| Evaluation: a substitute does not merge; origin is never inferred | As above |
| Evaluation: an interchange round trip preserves every mapped supply field | Gap, scheduled in `interchange-package-import` (SMA-10); no interchange contract exists yet |
| Negative result: `no_permitted_source` and raw-only groups with a reason | `Exclusion.kind` in `kn.supply.coverage_model`, `test_coverage_rules.py::test_an_excluded_item_is_accepted_with_its_reason` |

## Audit checks

1. **Implementation validation.** On the starting tree, `pytest tests/supply` passed 110 cases
   (`baseline.xml`) and `make contract-check` passed. Record
   [0083](0083-part-supply-model-vendor-information-coverage.md) reproduces: 11 groups, 429
   native fields across the seven channels with fields, nine channels in all, and 195 dictionary
   rows with a decision. The matrix now has 121 field IDs, the 114 of record 0083 plus the seven
   that record [0086](0086-part-supply-model-supply-model-contracts.md) added. Record 0086's
   gates reproduce in `test_gates.py`, `test_contract.py`, and the PostgreSQL suite below. The
   current-state page matched the commands and interfaces. It described the offer and MPN
   matching that SMA-01 and SMA-02 changed, and now has an identity-keys section.
2. **Specification conformance.** Every clause maps to a test in the table above. The one gap,
   the interchange round trip, is scheduled (SMA-10). The consumers' expectations match:
   - `microelectronics-domain-contracts` extends through `Dictionary.extend` and its own field
     namespaces.
   - `inventree-adapter-profiles` classifies every supply field in its loss report.
   - The InvenTree `ManufacturerPart` and `SupplierPart` keys (legal manufacturer plus MPN,
     supplier plus SKU) now equal the profile blocking keys.
   - `interchange-contract` validates one example per supply class.
3. **Design scope.** These decisions would be expensive to change later.
   - Field IDs, and the matrix as the source of the contract binding.
   - The identity keys: legal manufacturer plus `mpn-v1` MPN, and supplier plus SKU. Profile
     versions are recorded with every match.
   - Claim-backed row keys over content and source version, excluding `recorded_at`, and
     projection rows keyed by KN ID.
   - Parameter IDs `param.<profile>.<field>`, the condition-set JSON, and the normalized unit
     with its conversion rule.
   - The `supply.parameter-strict-v1` comparison profile, and the `supply.source-terms-v1` licence
     policy.

   A new domain adds parameters and its own contracts. A new channel adds a matrix channel and is
   checked by `unclassified`. A new counterpart maps through the interchange contract. None
   needs a breaking change.
4. **Corner cases.**
   - Empty and missing: a price break without quantity, currency or time; a value without
     numbers or text; a notice without its kind.
   - Duplicate: native fields, dictionary rows, list items, and the PostgreSQL unique keys.
   - Out of order: readings sorted by observed time and key; numbers out of order (SMA-05).
   - Malformed: unknown units, a conversion that would round, fractional counts, floats, naive
     times, and partial-date shapes.
   - Oversized: counts beyond `BIGINT` (SMA-06).
   - Hostile: the matrix must be ASCII, and YAML is parsed with `safe_load`.
   - Time: readings observed or recorded after `as_of` are ignored, so clock skew cannot make a
     future reading current.
   - Unicode: NFKC folds fullwidth MPN text (SMA-01 cases).
   - Second currency: each currency is its own series.
   - Rerun and rebuild: identical claim keys, and the projection upsert changes nothing for the
     same facts (`test_rows_are_idempotent_and_projections_refresh`).
   - Interruption and concurrency: one savepoint per write in the caller's transaction.
5. **Best practices.** Production code is typed, uses named constants (`WILDCARD`,
   `INTEGER_MAX`), and adds no dependency. Tests are deterministic and network-free. Code and
   matrix are ASCII. `kn.supply` writes nothing to the console. `parameters.py` is 267 lines
   (264 before the audit), `tests/supply/fixtures.py` 257, and `test_coverage_rules.py` 279. All
   are near the 250-line guideline with no clear seam, so new tests went to `test_coverage.py`,
   `test_identity_keys.py` and `test_row_rules.py`.
6. **Debt.** A search of `src/kn/supply`, `tests/supply` and the matrix found no `TODO`, `FIXME`,
   skip, `noqa`, `type: ignore` or `print`. No supply module branches on a source ID. SMA-03
   removed an unchecked parallel copy of the profile attributes. The tests assert identity
   decisions, refusals and stored rows, not internals.

## Acceptance evidence

Status: accepted on 2026-12-09. Every gate passed. No blocker remains.

Evidence is under `$DATA_DIR/supply/0087-audit/`: `baseline.xml`, the failing reports
`identity-red.xml`, `coverage-red.xml`, `rows-red.xml` and `contract-copy-red.xml`, the final
`green.xml`, the PostgreSQL runner `run_acceptance.py` with its `pg-*` results, `integration.log`
and `ci.log`. The probe scripts were scratch files and are summarized in the findings.

| Gate | Evidence |
| --- | --- |
| The coverage test fails on any unlisted vendor field | `unclassified` reports `Product.CarbonFootprint` and a near-miss of a wildcard prefix on the DigiKey channel, and every field of a blocked channel |
| MPN variants resolve as the identity rules require | Case, blank and NFKC variants: one part (`review` uncalibrated, `link` calibrated). Punctuation variants: separate parts. Packaging suffix: separate unless the mapping states the base MPN and the suffix, which then links |
| A domain contract that redefines a supply field is refused | `extension_problems` reports a planted `part.mpn` column and a planted supply entity class; the registry refuses a repeated field ID |
| Every finding has a severity, evidence and a disposition; no blocker accepted; fixes start red | The findings table; the red reports above |
| `make ci` passes with the scheduled tasks in the plan | See the verification commands |

### Verification commands

From the checkout, load `scripts/shared/common.sh` and run `kn_load_env`. For PostgreSQL, also run
`kn_db_test_env`.

- `uv run pytest tests/supply`: 145 passed (`green.xml`), 110 at the start.
- `uv run pytest tests/supply tests/identity`: passed.
- `make contract-compile`: regenerated the `kn.core.supply` artifacts for the two `kn.identity`
  attribute changes. Contract digest `4b930954...ec09`; other contracts unchanged.
- `.venv/bin/python "$DATA_DIR/supply/0087-audit/run_acceptance.py"`: the supply PostgreSQL
  tests and the combined model baseline passed 14 of 14 in a disposable database
  (`pg-8533bb56`).
- The same runner over `tests/integration`: 174 of 175 passed (`pg-9dcc7e2a`, `integration.log`).
  The failure was the identity write-scale benchmark at a 2.601 ratio against its 2.0 limit,
  measured while `make ci` ran beside it. Run alone it passed (`pg-2685ecba`). It uses the
  organization profile, which this audit did not change, and its finding ISC-04 belongs to
  [`performance-gate`](../plan.md#performance-gate).
- `make ci`: passed all checks and 1,912 lightweight tests, with 254 local-only cases deselected
  and run above (`ci.log`). The first run failed only `tests/e2e/test_cli.py::test_cli_golden_paths`,
  whose `contract-lint` golden pins the supply contract digest. The golden now has the new digest.
- `make lint-md`, `make lint-doc-links`, `make lint-spec-plan`, `git diff --check`: passed.

## Handoff

The plan stays at 146 tasks (122 agent, 24 human), with 81 agent tasks that have human
prerequisites. This audit left the plan and `manufacturer-name-resolution` joined it, before
`supply-crawler-digikey`, which now requires it. `interchange-contract`, `inventree-adapter-profiles`,
`microelectronics-domain-contracts`, `supply-crawler-review-kit`, and the `roboai` and `distedge`
domain contracts no longer require the audit. `interchange-package-import` gained the supply
round-trip gate. The `part-supply-model` registry row is now `shipped`, and its plan group is
gone. Statuses stay BLOCKED BY HUMAN=10, CLEAR=108, HUMAN-GATED=14, RUN NEEDED=14, and DELIVERY=136,
MODEL=10. The next agent task is `interchange-contract`. SMA-11 and SMA-12 are known limitations
with their reopening conditions. No commit or push was made.
