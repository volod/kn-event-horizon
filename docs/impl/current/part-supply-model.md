# Part and Supply Model

The [part and supply model](../../design/spec.md#part-and-supply-model) starts from the vendor
information coverage matrix, [`coverage.yaml`][matrix] under `contracts/core/supply/`. It lists
the information groups of the specification and the supply field IDs proposed for each. It also
lists what every studied vendor channel documents, and a decision for every attribute dictionary
proposal row. The matrix status is `proposed`. The supply contracts in
[`supply-model-contracts`](../plan.md#supply-model-contracts) fix the field IDs, types, and units.
No supply schema, table, or loader exists yet.

## Check the matrix

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/supply
```

`kn.supply.coverage.check(root)` loads the matrix from the project root, types it with
`kn.supply.coverage_model`, and raises `CoverageError` with every problem it finds. `make ci` runs
the same tests. They fail when:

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
  decision kind has no owner, or a parameter row lacks its value type, unit, or condition names;
- the match-profile field IDs for organizations, manufacturer parts, variants, and offers are not
  matrix fields, or a channel names a source ID that is not in the microelectronics catalogue;
- the file is not ASCII.

## Matrix contents

The 11 specification groups have 114 proposed field IDs. The namespaces extend the identity
profile IDs: `organization.*`, `part.*`, `family.*`, `model.*`, `variant.*`, `offer.*`,
`lifecycle.*`, `notice.*`, `parameter.*`, `physical.*`, `compliance.*`, `trade.*`, `document.*`,
`media.*`, `substitute.*`, and the time-series observations `price.*`, `stock.*`, and
`leadtime.*`. Fields marked `observed` are observations with an observed time. Fields marked
`per_jurisdiction` need the jurisdiction qualifier `trade.jurisdiction`.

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
| Bosch Sensortec BMI270 page and datasheet | V17 | documented | 12 / 6 / 1 | not located | `unknown` |
| Sensirion SHT45 catalogue page | V20 | documented | 5 / 3 / 0 | not read | `unknown` |
| STMicroelectronics STM32U5 pages | V01, V02, V12, V16 | blocked | - | not reachable | `unknown` |
| Infineon PSOC 6 pages | V05, V06, V14, V15 | blocked | - | not reachable | `unknown` |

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
- Sensirion's legal notice and disclaimer have no copyright or content-use clause. Its general
  terms of sale and purchase were not read.
- Mouser, Sensirion, STMicroelectronics, and Infineon terms are unread. Their channels record a
  blocker, and the matrix treats redistribution as forbidden until the
  [supply crawler terms dossiers](../plan.md#supply-source-terms-dossiers) read them.

### Attribute dictionary decisions

The 195 rows of `08_attribute_dictionary.json` each have a decision. Parameter IDs are
`param.<field>` for the `ALL` profile and `param.<profile>.<field>` otherwise, because names such as
`sample_rate`, `interface`, and `model_id` repeat across profiles with different meanings. Units
are ASCII symbols. `per_modality` means the unit follows the sensor modality, and `a|b` lists the
admissible units by sub-type.

| Decision | Rows | Owner |
| --- | --- | --- |
| `parameter`: shared dictionary parameter with value type, unit, and condition names | 119 | `supply-model-contracts` |
| `core`: maps to core supply fields | 15 | `supply-model-contracts` |
| `organization`: maps to organization fields, never stored on a part | 2 | `supply-model-contracts` |
| `domain_observation`: workload, benchmark, or system measurement with a boundary | 41 | `microelectronics-domain-contracts` |
| `domain_class`: facility and IP-block attributes | 10 | `microelectronics-domain-contracts` |
| `domain_provenance`: design country and fab, assembly, and test sites | 4 | `microelectronics-domain-contracts` |
| `classification`: product form, product class, technology and application tags | 4 | `microelectronics-domain-contracts` |

The seed reconciliation still reports these rows as `needs_mapping`. Their decisions become typed
contracts in the owning tasks.

## Known limitations

- The STMicroelectronics and Infineon channels are blocked. `www.st.com` does not answer the
  agent's fetcher, although it opens in the owner's browser. The Infineon part page renders its
  product body by script, and its terms URLs return HTTP 404. NXP's ordering and parametric
  tables are also script-rendered. The
  [supply crawler tasks](../plan.md#provide-supply-source-access) plan an owner-assisted capture
  for these pages. Until a crawler is accepted, their parts enter through curated datasheet
  observations.
- The Nexar type list is published only through GraphQL introspection on the data endpoint. The
  matrix covers the fields shown in Nexar's documentation examples. Document, image, CAD, and full
  description types are unclassified until the schema is read during onboarding.
- The Mouser field list comes from the V2 swagger. Several fields (`RTM`, `IPCCode`,
  `AttributeCost`, `ActualMfrName`) are undocumented and stay raw-only until a sample shows their
  meaning.
- Parameter units are proposals. They do not yet resolve in a unit registry, and they are not
  checked against InvenTree's pint registry.

## Verification

[Task record 0083](../records/0083-part-supply-model-vendor-information-coverage.md) holds the
documentation URLs, page status, and test evidence.

[matrix]: ../../../contracts/core/supply/coverage.yaml
