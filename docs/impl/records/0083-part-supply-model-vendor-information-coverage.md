# Vendor information coverage

## Work contract

```markdown
#### vendor-information-coverage

The knowledge base must hold everything vendors publish about a part, so the target field set has
to be known before the contracts are fixed.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Execution stage: MODEL
- Research: yes
- Dependencies: Public documentation of representative vendor channels: manufacturer product pages
  and datasheets for the watchlist families, distributor API documentation for the catalogue rows
  C01-C03, and the InvenTree API schema. The 195 pending microelectronics attribute dictionary rows
  in the
  [seed reconciliation](current/ontology-taxonomy/seeds.md#unmapped-rows-and-ownership).
- User-visible outcome: The coverage matrix `contracts/core/supply/coverage.yaml` maps every
  information group in the specification to field IDs or an exclusion. It lists each studied
  channel's documented fields with a classification and licence notes on caching and
  redistribution.
- Scope boundary: Documentation reading only; no data endpoints are called. Field IDs are proposed
  here and fixed in `supply-model-contracts`.
- Data and artifact paths: `contracts/core/supply/coverage.yaml`, `tests/supply/`, and the task
  record.
- Execution path: Read each channel's public field documentation and classify every field. Add a
  test that fails on an unclassified group or field.
- Acceptance gates: Every group has field IDs or an exclusion reason. Every documented channel field
  is mapped, raw-only, or excluded with a reason. A channel whose documentation is inaccessible is
  recorded as a blocker, which is a valid negative result.
- Documentation target: A new `current/part-supply-model.md` page listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

The matrix is [`contracts/core/supply/coverage.yaml`](../../../contracts/core/supply/coverage.yaml)
with status `proposed`. `kn.supply.coverage_model` types it and `kn.supply.coverage.check` adds the
cross-reference checks; `tests/supply/` holds the acceptance and planted-defect tests. The
[current-state page](../current/part-supply-model.md) describes the shape, the channels, the
licence findings, and the known limitations.

Decisions:

- **Items, not only groups.** Each specification group lists content items, and each item has field
  IDs or an exclusion. The test compares each group's content text with the specification table,
  so a change to the table reopens the matrix review.
- **Unsourced notes are checked both ways.** An item whose fields no studied channel maps needs an
  `unsourced` reason, and a channel mapping makes such a note stale. This keeps the matrix honest
  about fields that exist only for curation or derivation.
- **Field IDs extend the identity profiles.** The existing `organization.*`, `part.*`, `variant.*`,
  and `offer.*` profile IDs are matrix fields, and a test keeps them so.
- **Prices, stock, and lead times are `observed` fields** of separate observation classes, never
  attributes of an offer. Parameter bounds are decimals in `parameter.unit`. The checker refused
  the first draft, which typed them as fixed-unit quantities.
- **Dictionary rows get decisions, not contracts.** 136 rows are supply work (119 shared
  parameters, 15 core, 2 organization). 59 rows belong to `microelectronics-domain-contracts`:
  benchmark and system measurements need a measurement boundary, and site provenance must never be
  inferred. Parameter IDs are profile-qualified because 9 field names repeat across profiles.
- **Licence vocabulary** reuses the crawler `export_policy` values plus `unknown`. Unread terms
  must record a blocker and cannot permit export.
- **No CLI command.** The matrix is a contract input checked by `make ci`. A `kn supply` command
  becomes useful only when contracts and loaders exist.

Channels studied, 2026-12-09, documentation only (through a web-fetch agent; no data endpoint):

| Channel | Pages read | Pages not read |
| --- | --- | --- |
| DigiKey v4 (C01) | `developer.digikey.com/node/2360/oas-download` (Swagger 2.0, full), `/api-user-agreement` | `/terms` and the pricing-by-quantity page redirect to SAML login |
| Mouser (C02) | `api.mouser.com/api/docs/V2` (full), `/V1` (partial) | `www.mouser.com` api-hub, api-search, and four terms URLs timed out |
| Nexar (C03) | Nexar support articles on query templates, lead time, similar parts, offer ID, part limits, filtering; `nexar.com/compare-plans`; `nexar.com/api/legal` | `octopart.com/api/v4/reference` and `octopart.com/api/terms` (HTTP 403); schema not read because it is on the data endpoint |
| InvenTree 1.7.3 | `docs.inventree.org/en/stable/api/schema/` (API 570); `company/serializers.py`, `part/serializers.py`, `common/serializers.py`, `common/models.py` at tag `1.7.3` | user parameter page (HTTP 404) |
| NXP (V03, V04, V13) | MCX N family page, Package/Quality tab, terms of use | `nxp.com/part/MCXN947VDFT` body is script-rendered |
| Bosch Sensortec (V17) | BMI270 product page; datasheet BST-BMI270-DS000-08 revision 1.6 (text extracted locally) | content terms not located |
| Sensirion (V20) | SHT45 catalogue page | legal notice not read |
| STMicroelectronics (V01, V02, V12, V16) | none | product page and terms timed out twice |
| Infineon (V05, V06, V14, V15) | none | part page body script-rendered; terms URLs HTTP 404 |

Findings for later tasks (also on the current-state page):

- DigiKey agreement section 5.1(e) forbids building a database from DigiKey data, which conflicts
  with retained observations. The Nexar terms limit storage to 24 hours and forbid historical price
  and inventory trends. Neither distributor channel can feed the price and stock time series under
  its standard terms. Distributor onboarding is not in the forward plan. The finding goes to
  whichever task first onboards C01 to C03, and to the
  [source terms review](0231-microelectronics-elt-microelectronics-source-terms-review.md) for its
  vendor dossiers.
- The Mouser, Bosch Sensortec, Sensirion, ST, and Infineon terms were not read. The matrix records
  these as blockers, and the terms review must read them before sampling.

## Acceptance evidence

Status: accepted.

- Every group has field IDs or an exclusion: 11 groups, 83 items, 114 field IDs, no exclusions;
  18 items carry an `unsourced` reason.
- Every documented channel field is classified: 429 native fields across seven channels with fields.
  Every raw-only or excluded field has a reason. Two channels are `partial` with a blocker, and two
  are `blocked`. The task accepts an inaccessible channel as a recorded blocker.
- Every one of the 195 attribute dictionary rows has a decision with an owner.
- A test fails on an unclassified group item or channel field:
  `test_an_unclassified_group_item_is_refused` and
  `test_a_channel_field_needs_exactly_one_classification`, plus planted defects for every other
  rule in `tests/supply/test_coverage_rules.py`.
- `uv run pytest tests/supply --cov=kn.supply`: 41 passed, 100% line and branch coverage of
  `kn.supply`.
- A regression case (`test_a_channel_field_names_at_least_one_native_field`) first failed with an
  `IndexError` on an empty native list without a classification. The validator now checks the
  list first.
- The first `make ci` run failed the complexity gate on `_group_problems` (cognitive complexity
  18). The per-item checks moved to `_item_problems`.
- `make ci`: passed, with 1794 tests passed and 241 deselected. `make lint-md` passed with no
  broken links. `git diff --check` is clean.

## Handoff

Remaining work belongs to `supply-model-contracts`, which fixes field IDs, types, units, and
condition names and sets the matrix status to `fixed`, and to `microelectronics-domain-contracts`,
which owns the 59 domain rows. `vendor-information-coverage` leaves the `Requires` of
`supply-model-contracts` and `part-supply-model-implementation-audit`. `part-supply-model` stays
`planned`.

`make plan-status` before and after: 122 to 121 tasks; agent lane 109 to 108; human lane 13;
CLEAR 95 to 94; MODEL 12 to 11. The next priority agent task is `supply-model-contracts`.
