# Space portfolio and programs

## Work contract

Direct request of the project owner: add structured support for a product portfolio and for programs
with a common end result to the space domain, as described in the owner-supplied
`HSN_Open_Ecosystem_Summary_EN.pdf`, update the specification and review the related plan. The owner
then clarified that the document only adds topics to the space design. It needs new sources and
functionality, and it must not restrict the space ontology or be compared with it.

This change covers the specification, the space design and the plan. It changes no code.

## Implementation and decisions

- New capability `space-programs` with its own specification section, because portfolio, programs,
  technology requests and funding have an evaluation of their own.
- Additions only. No existing class, axis, table, source or identifier changes. The portfolio scheme
  is an independent axis without a crosswalk to another scheme.
- Categories, roles and statuses are vocabulary instead of closed contract enums, so later portfolios
  and programs need data only. The HSN document is the first content, not a special case.
- All parts of the document are in scope: portfolio, programs, and coordination through technology
  requests.
- The first plan named IDEaS and CanadaBuys, NATO ACT and JATEC, and Horizon Europe as new sources. The
  owner corrected this on 2026-12-28: these pages describe program ideas and no specific products. They
  are now reference links only, and the group `space-product-sources` replaces them.
- The [product data sources](../../design/domains/space.md#product-data-sources) were chosen by a web
  search and by opening each page. Included sources name specific products. Pages that refused the
  request, needed a login or listed no products are named there with the reason.
- The owner decided on 2026-12-28 that the product list stays open for future products of a defined
  subdomain. An entry can therefore name a domain without a category, every source refresh can add
  products, and unassigned products stay visible.
- The owner then asked for a design of all new structures and the tasks for them. The
  [data structures page](../../design/domains/space-portfolio.md) defines them.
- An earlier draft added a table `product_specification`. The review of the code showed that the shared
  `parameter_observations` and attribute dictionary already type a reading of any KN object, so the
  draft would have repeated their rules. The shared table gains a version and a missing reason instead.
- Open needs, unassigned products and products that a source no longer lists are derived at read time.
  The earlier draft stored an open need as an entry without an item, which could become stale.
- Plain links use relation assertions, so `contract_award` does not change. Funding uses the existing
  `Opportunity` class.
- Targets stay apart from achieved results, and potential partners from confirmed ones, under the
  existing knowledge integrity rules.
- Curated rows required an HTTP(S) citation, which a supplied file does not have. The curated method
  gains a citation of a registered owner document for every domain.
- Work on the document is separate from the public sources, so that a missing approval of a source does
  not hold up the first result.
- `domain-seeds` moved ahead of its new first consumer. Its tasks are unchanged.
- The document prints the sixth domain with the number 5 and the fifth program as "Operational
  removal of light class". Rows keep the printed text. The owner confirmed "Light-class launch" as
  the display name on 2026-12-28.
- The owner decided on 2026-12-28 that the HSN content may appear in dashboards and exports. Its export
  policy is `permitted`. Other owner documents keep the default `owner_private`.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/domains/space/store.py` | Plan review. No production code calls the space writer, the space page states that no loader or projection fills the tables, and no task owned it, while every space source task promises loaded rows. Same cause as `supply-row-writer` | `space-row-writer`: a synthetic source fills each table kind, and a rebuild gives identical rows |

## Acceptance evidence

Status: accepted. `make ci` passed with 4297 tests, and `make lint-spec-plan` and `make lint-md`
report no finding for the final text. No code changed, so no database or heavy test applies.

## Task review

Not required, the group audit reviews it.

## Handoff

Tasks before: 177. After: 201. The first ready tasks are `space-row-writer`,
`owner-document-citations` and `domain-seed-import`. `authorize-space-product-sources` holds the
owner's decision on sampling the product sources. Registry: `space-programs` is `planned`.
