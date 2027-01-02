# Part and Supply Model

The [part and supply model](../../design/spec.md#part-and-supply-model) is the registered storage
contract `kn.core.supply` in the `supply` schema, built from the vendor information coverage
matrix, [`coverage.yaml`][matrix] under `contracts/core/supply/`. The matrix lists the
specification's information groups and their field IDs, what every studied vendor channel
documents, and a decision for every attribute dictionary proposal row. Its status is `fixed`: each
of its 121 field IDs is one column of the [storage contract][contract] with the same stable ID,
type, enum and stored unit. `kn.supply` supplies typed rows, the shared attribute dictionary,
comparison profiles, offer time series with freshness labels, and an idempotent writer. No source
loader or fact projection writes supply rows yet. The [InvenTree read
import](inventree-exchange.md#read-import) writes claims of the supply field IDs;
prices, availability and parameters carry conditions that tell their readings apart. Package
export reads those claims. The [microelectronics source
tasks](../plan.md#microelectronics-sources-and-observations----microelectronics-elt) still need the rows.

## Check the model

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/supply
make contract-check
```

`kn.supply.coverage.check(root)` loads the matrix from the project root, types it with
`kn.supply.coverage_model`, and raises `CoverageError` with every problem it finds.
`kn.supply.contract.binding_problems(coverage, contract)` compares the matrix with the contract.
`make ci` runs both through `tests/supply`. They fail when:

- a specification group is missing or its content text differs from the specification table;
- a group item has neither field IDs nor an exclusion with a reason;
- a channel field is not classified exactly once as `mapped`, `raw_only`, or `excluded`, a raw-only
  or excluded field has no reason, or a mapped field names an undefined field ID;
- a field ID is defined twice or used by no group item;
- an item that no studied channel maps has no `unsourced` note, or a stale note remains on an
  item that a channel maps;
- a channel is `partial` or `blocked` without a blocker, a blocked channel lists fields, or unread
  terms lack a blocker or claim an export policy other than `forbidden` or `unknown`;
- an attribute dictionary proposal row has no decision, a decision row is not in the proposal, a
  decision kind has no owner, or a parameter row lacks its value type, unit form, or condition
  names;
- a quantity field's unit is not a normalized unit of the shared unit registry, or a parameter
  unit, alternative unit or curve x-axis unit is not in the registry;
- a condition name repeats or is not lower snake case, or a `by_modality` parameter lacks the
  `modality` condition;
- a match-profile field ID of any of the seven supply classes is not a matrix field, or a channel
  names a source ID that is not in the microelectronics catalogue;
- a matrix field is not a contract column, a contract column outside `supply.` is not a matrix
  field, or a column's type, enum, partial-date marker, stored unit or selection policy differs
  from the matrix and the [update policy](../../design/spec.md#update-policy) mode table;
- a registered contract other than supply declares a field in a supply namespace or a supply
  entity class;
- a table's `kn.identity` attributes differ from its match profile, or a unique index of an
  identity table is not a blocking key of its profile;
- the file is not ASCII.

`kn.supply.coverage.unclassified(coverage, channel_id, delivered)` lists every delivered native
field that the channel does not classify. A native entry ending in `.*` classifies every field
below its prefix. A blocked channel classifies none, and an unknown channel raises
`CoverageError`. A source sample, investigation report or review report calls it on the native
fields it saw, so a vendor field missing from the matrix cannot pass unnoticed.

## Storage contract

The contract source is `src/kn/contracts/resources/supply/1.0.0.json`, linked as
[`supply.odcs.json`][contract]; its local reference catalog resolves entity classes, relations,
match profiles, normalizers, comparators, units, the comparison profile, the licence policy and
lineage. It registers 24 tables and 257 fields, after the evidence claims in the
[deployment set](data-contracts.md#deployment-set). Structural keys and provenance use
`supply.<table>.<column>` IDs. Every table declares external human verification coverage.

| Kind | Tables | Rows |
| --- | --- | --- |
| Object projections | `organizations`, `product_families`, `product_models`, `manufacturer_parts`, `orderable_variants`, `supplier_offers`, `document_references` | One row per KN ID with the selected facts, `kn.entityClass`, `kn.identity` and its match profile |
| Set projections | `organization_brands`, `organization_aliases`, `organization_tax_ids`, `part_aliases` | One row per accumulated item |
| Offer time series | `price_observations`, `stock_observations`, `leadtime_observations` | One row per reading; never overwritten |
| Cited declarations | `lifecycle_declarations`, `compliance_declarations`, `trade_declarations`, `organization_control` | One declared statement per row |
| Observations and links | `parameter_observations`, `document_links`, `media_references`, `vendor_categories`, `substitute_relations` | One stated item per row |

The roles of an organization are [classifications](object-identity.md#classifications). The coverage
matrix names their field with the type `classification`, which no supply table has.

Projection rows carry `projected_at` and `fact_digest`, the SHA-256 over the canonical fact
versions they reflect, with lineage to `evidence.canonical_facts`. Claim-backed rows carry the
source ID, source record version, evidence ID, assertion type, and observed and recorded times.
Their key is the content digest over everything except `recorded_at`, so a rerun of one record
version adds nothing and a new reading is a new row. KN IDs and claim references are checked by
their engines; no SQL foreign key crosses a contract.

PostgreSQL enforces:

- a unique manufacturer part per legal manufacturer and `mpn-v1` normalized MPN, so one MPN from
  two manufacturers is two parts, and one supplier offer per supplier and SKU;
- required price break quantity, unit price, currency, customer class and observed time;
- exactly one statement per compliance and per trade declaration, a notice identifier with its
  kind, and a normalized unit with its conversion rule;
- a raw value or a missing reason in each parameter observation, never both and never neither, and no
  number, text or unit beside a reason;
- enums, the admitted assertion types of each declaration table, partial ISO dates of the calendar,
  and `NUMERIC(38,18)` exact decimals.

### Identity keys

The unique keys agree with the [match profiles](../../../contracts/core/identity/README.md), so a
record that shares a key with a known object never mints a second one whose projection row would
collide:

- `identity.manufacturer_part` `1.1.0` compares the `mpn-v1` MPN: NFKC, surrounding blanks and
  case never make a second part. Punctuation and inner spaces are significant, so `LM358-DR` and
  `LM358DR` are two parts. A full orderable MPN such as `LM358DR` is its own exact MPN; it
  reaches the base part `LM358D` only when the source mapping states the base MPN and the
  `part.packaging_suffix`.
- `identity.supplier_offer` `1.1.0` blocks on supplier and SKU, the contract's unique key. The SKU
  is a source-qualified discriminator. A known SKU without its variant links when the profile is
  calibrated. A known SKU that names another variant goes to review, because the variant
  discriminates.

Profiles still ship uncalibrated, so every scored match waits for review. The first
[calibration run](object-identity.md#match-calibration) left every class review-only.

Quantity columns store the registry's normalized unit: `physical.length`, `width` and `height` in
`m`, `physical.weight` in `kg`, `physical.peak_reflow_temp` in `K`, and
`physical.peak_reflow_time` in `s`. `kn.units` names the usual published unit and the conversion
rule. Matrix date fields are partial ISO dates. The price, stock, lead-time, media and document
tables declare `kn.licensePolicy` `supply.source-terms-v1`: export is not allowed until a source's
terms permit it.

### Selection policies

Every matrix field declares its `kn.updatePolicy`, which canonical fact selection reads:

| Mode | Fields | Rank and evidence |
| --- | --- | --- |
| `fixed` | Legal manufacturer, exact MPN, variant part and ordering suffix, offer supplier, SKU and variant, family and model manufacturer | Third-party rank; `part.mpn_normalized` is derived |
| `latest_observed` | Price, stock and lead-time fields; declared lifecycle status and dates | First-party rank; freshness 7 days for prices and lead times, 1 day for stock, 30 days for lifecycle |
| `accumulate` | Aliases, brands, tax IDs, parent, part aliases, categories, keywords, documents, notices, media, substitutes, parameters | Third-party rank, secondary evidence |
| `priority` | Every other descriptive, physical, compliance and trade field | Compliance and trade fields need primary evidence |

Stock, lifecycle, parent and parameter fields are `highImpact`. A derived or extracted origin or
trade classification is never eligible, because those fields require primary evidence.

### Typed rows and writes

`kn.supply.objects` holds the projection rows and `parts_offered`, which counts the manufacturer
parts behind offers once each. `kn.supply.observations` and `kn.supply.declarations` hold the
claim-backed rows. They refuse a price break without quantity, currency or an aware observed time,
a non-positive break, a float price, a count above the `BIGINT` range, a substitute of a part with
itself, and a self-controlling organization. Trade and control rows must be `declared`, compliance
rows `declared` or `observed`, and lifecycle rows `declared` or `reported`; any other assertion
type is refused, and `derived` never passes. The contract enum of each table is the rule for the rows
and for PostgreSQL. `declared_origin` reads only trade
declarations, so a headquarters country never becomes an origin. It returns the `country` of the
newest declarations. When declarations with the same newest observed time name different countries,
`country` is null and `conflicting` lists them.

`kn.supply.store.write(connection, rows)` writes in a savepoint of the caller's transaction.
Claim-backed rows reuse the evidence writer: a repeated key is a no-op and changed content under
a stored key fails. Projection rows upsert on their primary key and change only when the selected
facts change.

### Attribute dictionary and comparison

`kn.supply.dictionary.load_dictionary(root)` types the 119 supply-owned parameters. Each has a
value type, one registry unit, alternative units by sub-type, or the `by_modality` rule, a curve
x-axis unit where needed, and its closed condition names. `Dictionary.extend(rows, owner)` adds a
domain's parameters and refuses a defined ID.

`kn.supply.parameters.observe` types a published reading. It keeps the raw value and unit,
converts minimum, typical and maximum exactly to the normalized unit with the rule, and stores text,
lists, dimensions and curve points as canonical JSON. It refuses undeclared conditions, a missing
modality, a unit of another quantity type or outside the registry, a conversion that would round,
a fractional count, repeated list items, a typical value under a limit qualifier, and numbers
out of the order minimum, typical, maximum.

The subject of a reading can be any KN object. `subject_version` is the version or revision of the
subject that the reading applies to, as stated, and it is part of the row key. Two versions of one
product therefore have two rows. A value that the source leaves out has a row with a
`missing_reason` and no value or unit. The reasons are `kn.evidence.vocabulary.MissingReason`, the
ones of evidence claims. Such a reading still names its qualifier and conditions, so it says which
value is missing. A reading that gives a reason and a value is refused.

`kn.supply.comparison.compare` applies a comparison profile. The contract's
`supply.parameter-strict-v1` compares two observations only with the same parameter, qualifier and
normalized unit, and equal values for every declared condition after unit normalization. A
domain profile names its own gate conditions. Under every profile a missing value is never compared,
also not with zero or with another missing value. Two readings of one product are compared only for
the same version, and a version on one side only is a difference. A version names a state of its own
product, so it is no difference between two products.

### Offer series

`kn.supply.series.label(readings, as_of, thresholds)` labels each price break, stock kind or lead
time series known at `as_of`. The newest reading is `current` within its freshness threshold and
`stale`, with its age, past it; older readings are `superseded`. Readings that share the newest
observed time and state the same content share that label. If their content differs, each of them is
a `conflict` until a later reading settles the series. Row keys, source versions and recording times
never choose between them. The threshold is the source's
own, such as its monitoring `freshness_seconds`, or the field policy's default.

### Units

The shared registry `kn.engine.mapping.units` gained the dictionary units: resistance, charge,
ratio, magnetic flux density, acceleration in standard gravity, angular rate in degrees per hour,
sample and operation rates, voltage noise density, years, small energies and byte data rates.
Logarithmic levels, counts and noise densities without an exact factor compare only within their
own symbol.

## Matrix contents

The 11 specification groups have 121 fixed field IDs. The namespaces extend the identity
profile IDs: `organization.*`, `part.*`, `family.*`, `model.*`, `variant.*`, `offer.*`,
`lifecycle.*`, `notice.*`, `parameter.*`, `physical.*`, `compliance.*`, `trade.*`, `document.*`,
`media.*`, `substitute.*`, and the time-series observations `price.*`, `stock.*`, and
`leadtime.*`. Fields marked `observed` are observations with an observed time. Fields marked
`per_jurisdiction` are stored with a jurisdiction column: `trade.jurisdiction` on trade
declarations, and a structural jurisdiction on compliance declarations and organization tax IDs.

Fixing the matrix added the relation fields `family.manufacturer`, `model.manufacturer`,
`model.family`, and `part.model`, and the parameter fields `parameter.value_text`,
`parameter.normalized_unit`, and `parameter.conversion_rule`. `parameter.conditions` became a
canonical JSON condition set, and the conflict-minerals report and material declaration became
cited URIs on compliance declarations. Quantity units became the registry's normalized units.

The groups hold 83 content items. Every item has field IDs, so no group needed an exclusion.
Eighteen items have field IDs that no studied channel maps, and each records why in `unsourced`:

- GLEIF (`microelectronics:C07`) is the candidate for the LEI and for parent or control.
- Curated datasheet observations supply the family, silicon revision, longevity date, change
  notices, and the manufacturer's minimum order quantity and order multiple.
- KN derives the normalized MPN and computes document and media hashes.
- No studied channel documents brands apart from the legal manufacturer, vendor keywords, a vendor
  update time, a GTIN or EAN, a conflict-minerals report, a declared country of origin, image
  credits, or a ship-from region. Distributors document only the request site.

### Studied channels

Documentation was read on 2026-12-09. No data endpoint was called.

| Channel | Source IDs | Access | Native fields mapped / raw-only / excluded | Terms | Export policy |
| --- | --- | --- | --- | --- | --- |
| DigiKey Product Information v4 | C01 | documented | 44 / 16 / 26 | read | `forbidden` |
| Mouser Search API V1, V2 | C02 | documented | 34 / 11 / 8 | not reachable | `unknown` |
| Nexar (Octopart) Supply GraphQL | C03 | partial | 23 / 9 / 11 | read | `forbidden` |
| InvenTree 1.7.3 (API 570) | counterpart | documented | 35 / 64 / 103 | MIT | `owner_private` |
| NXP MCX N family pages | V03, V04, V13 | partial | 15 / 3 / 0 | read | `restricted` |
| Bosch Sensortec BMI270 page and datasheet | V17 | documented | 12 / 6 / 1 | read | `restricted` |
| Sensirion SHT45 catalogue page | V20 | documented | 5 / 3 / 0 | read | `owner_private` |
| STMicroelectronics STM32U5 pages | V01, V02, V12, V16 | blocked | - | not reachable | `unknown` |
| Infineon PSOC 6 pages | V05, V06, V14, V15 | blocked | - | read | `restricted` |

The InvenTree exclusions are mostly inventory, order, pricing-aggregate, and personal-data fields
outside the [InvenTree exchange boundary](../../design/spec.md#inventree-exchange).

### Licence findings

- DigiKey's API user agreement forbids using DigiKey data to create or update your own database
  (section 5.1(e)), bulk download, and disclosure to third parties. It also requires attribution.
  Retained price and stock observations conflict with 5.1(e). A DigiKey source needs DigiKey's
  written permission or the curated-observation route.
- Nexar's API terms forbid storing data for more than 24 hours (1.2(vi)) and historical price or
  inventory trends (1.6). They also forbid self-hosting datasheets and images, and they require a
  followable link to Octopart. Nexar prices and stock cannot form the specification's observation
  time series.
- NXP permits reproduction only unmodified for personal non-commercial use. Facts enter as cited
  curated observations, and documents stay link-and-hash references.
- Bosch Sensortec's legal note forbids copying, dissemination, alteration, or making content
  accessible to third parties for commercial purposes, and grants no licence to Bosch intellectual
  property. It is silent on storage, automated access, and AI training. Facts enter as cited
  observations, and documents stay link-and-hash references.
- Sensirion's legal notice, disclaimer and terms of sale (version 1.13) have no clause on website
  content. Nothing grants redistribution, so its data stays private.
- The [source dossiers](microelectronics-domain.md#source-dossiers) turn the NXP, Bosch Sensortec and
  Sensirion findings into a proposed route for each.
- Infineon permits unmodified copies for non-commercial or personal use only.
- Mouser and STMicroelectronics terms are unread and known only from
  [quotations](../../../domains/microelectronics/sources/dossiers/vendor-search.md). Their channels
  record a blocker, and the matrix treats redistribution as forbidden until the
  [supply crawler terms dossiers](../plan.md#supply-source-terms-dossiers) read them.

### Attribute dictionary decisions

The 195 rows of `08_attribute_dictionary.json` each have a decision. Parameter IDs are
`param.<field>` for the `ALL` profile and `param.<profile>.<field>` otherwise, because names such as
`sample_rate`, `interface`, and `model_id` repeat across profiles with different meanings. A
parameter names one registry `unit`, admissible `units` by sub-type, or `unit_rule: by_modality`,
where the unit follows the sensor modality stated as the `modality` condition. The six
`by_modality` rows gained that condition. A curve also names its `x_unit`.

| Decision | Rows | Owner |
| --- | --- | --- |
| `parameter`: shared dictionary parameter with value type, unit, and condition names | 119 | `supply-model-contracts` |
| `core`: maps to core supply fields | 15 | `supply-model-contracts` |
| `organization`: maps to organization fields, never stored on a part | 2 | `supply-model-contracts` |
| `domain_observation`: workload, benchmark, or system measurement with a boundary | 41 | `microelectronics-domain-contracts` |
| `domain_class`: facility and IP-block attributes | 10 | `microelectronics-domain-contracts` |
| `domain_provenance`: design country and fab, assembly, and test sites | 4 | `microelectronics-domain-contracts` |
| `classification`: product form, product class, technology and application tags | 4 | `microelectronics-domain-contracts` |

The 136 supply-owned rows are typed: the 119 parameters in the attribute dictionary and the 17
`core` and `organization` rows as the contract fields they map to. The vocabulary seed
reconciliation still lists all 195 rows as `needs_mapping`, because they are attributes rather
than vocabulary concepts. The 59 domain rows become contracts in `microelectronics-domain-contracts`.

## Known limitations

Each entry names the open task that owns it.

- Supply rows name no predecessor. A curated correction with the same observed time as the row it
  corrects is therefore a `conflict` until a later reading. The planned task `supply-row-writer`
  owns this.
- The STMicroelectronics and Infineon channels are blocked. `www.st.com` does not answer the agent's
  fetcher, although it opens in the owner's browser. The Infineon part page renders its product body
  by script, and its terms URLs return HTTP 404. NXP's ordering and parametric tables are also
  script-rendered. `provide-supply-source-access`, `supply-crawler-st`, `supply-crawler-infineon`
  and `supply-crawler-nxp-captures` plan an owner-assisted capture for these pages. Until then,
  their parts enter through curated datasheet observations.
- The Nexar type list is published only through GraphQL introspection on the data endpoint. The
  matrix covers the fields shown in Nexar's documentation examples. Document, image, CAD, and full
  description types stay unclassified until `supply-crawler-nexar` reads the schema.
- The Mouser field list comes from the V2 swagger. Several fields (`RTM`, `IPCCode`,
  `AttributeCost`, `ActualMfrName`) are undocumented and stay raw-only until the sample of
  `supply-crawler-mouser` shows their meaning.
- No loader writes supply rows yet, and no engine projects canonical facts into the object tables.
  The typed rows, writer and fixtures define their shape for the first writers. The planned task
  `supply-row-writer` owns this.
- Condition values are tokens or quantities with a registry unit. Condition names are closed per
  parameter, but no catalogue types each condition name's value kind across parameters. The planned
  task `supply-row-writer` owns this.
- The `legal-name-v1` normalizer keeps `n v` and `nv` as different tokens. With
  `STMicroelectronics N.V.` already registered, `STMICROELECTRONICS NV` mints a second organization.
  Aliases and brands are also absent from the blocking keys. Each duplicate manufacturer can
  duplicate all its parts. [`manufacturer-name-resolution`](../plan.md#manufacturer-name-resolution)
  fixes this before the first supply crawler.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- Parameter units resolve in the KN unit registry but are not checked against InvenTree's pint
  registry; the InvenTree adapter profile maps them.
- Logarithmic levels, noise densities and counts compare only within their own symbol; the
  registry has no exact factor between them.
- MPN punctuation and inner spaces are significant, and no normalizer strips a vendor's ordering
  suffix. A channel that rewrites `LM358-DR` as `LM358DR`, or reports only the full orderable MPN,
  mints a separate part until a reviewer merges it or the source mapping states the base MPN and
  the suffix. Folding punctuation could merge distinct parts. A channel sample that rewrites MPN
  punctuation reopens this.

## Verification

[Task record 0083](../records/0083-part-supply-model-vendor-information-coverage.md) holds the
documentation URLs, page status, and test evidence of the matrix.
[Task record 0086](../records/0086-part-supply-model-supply-model-contracts.md) holds the
contract decisions and acceptance evidence.
`tests/supply/test_gates.py` covers the specification's fixtures,
`tests/supply/test_identity_keys.py` the MPN and SKU variants under the match profiles,
`tests/supply/test_row_rules.py` every row refusal, `tests/integration/test_supply.py` the
PostgreSQL constraints, and the [combined model baseline](data-contracts/model-baseline.md) one
row of every supply table.

[matrix]: ../../../contracts/core/supply/coverage.yaml
[contract]: ../../../contracts/core/supply/supply.odcs.json
