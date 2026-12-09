# 0084 Supply crawler tasks

## Work contract

Direct request after [record 0083](0083-part-supply-model-vendor-information-coverage.md): plan a
separate, robust crawler for every important data source of the part and supply model, tuned with
the owner's involvement, instead of the agent fetching vendor data itself. The owner reported that
`www.st.com` opens in their browser while it times out for the agent's fetcher.

## Implementation and decisions

- The plan gains the `supply-crawlers` delivery group after `microelectronics-elt`. It has one
  crawler task and one owner tuning task for each of the eight channels studied in the coverage
  matrix: DigiKey, Mouser, Nexar, NXP, Bosch Sensortec, Sensirion, STMicroelectronics, and
  Infineon. Other catalogue rows (for example ams OSRAM and Melexis) can join through the same
  pattern once they are chosen.
- The owner takes part where an agent cannot. `provide-supply-source-access` covers API accounts
  and saved copies of pages the agent's network cannot reach. `authorize-supply-crawler-sampling`
  decides route and budget per source. Each `tune-supply-crawler-*` task is a review loop: the owner
  compares sample output with the vendor's own pages, and the agent applies each correction
  test-first until the owner signs off. `approve-supply-crawler-enablement` follows the audit.
- `supply-crawler-review-kit` builds the shared tooling once: a review report that compares a
  sample run with the source's matrix channel, and a prefetched package profile for owner-saved
  pages with a URL, time, and saver manifest. No browser automation is planned. The specification
  allows a browser only with explicit approval and forbids login, paywall, and captcha bypass.
- Crawler tasks run in sequence: API sources first, then static manufacturer pages, then the two
  owner-capture sources. This follows the TDD growth rule, under which each source reruns the
  suites of earlier sources. Tuning tasks do not block the next crawler.
- The terms findings stay binding. DigiKey 5.1(e) and Nexar's 24-hour limit constrain what their
  crawlers may store. NXP and Bosch Sensortec facts enter as cited observations. A source with no
  permitted route closes in the closed-research register and falls back to
  `microelectronics-curated-datasheets`.
- Evidence already gathered went into the coverage matrix:
  - Bosch Sensortec's legal note is now read, with export policy `restricted`.
  - Sensirion's legal notice has no content-use clause, and its terms of sale remain unread.
  - The ST blocker notes that the site opens in the owner's browser.

## Acceptance evidence

Status: accepted (plan change).

- `make lint-spec-plan`: 0 findings in the plan check and the research register check.
- `make plan-status`: 143 tasks, agent lane 119, human lane 24.
- `uv run pytest -q tests/supply`: 41 passed after the matrix licence updates.

## Handoff

- Task counts: 121 to 143 (agent lane 108 to 119, human lane 13 to 24). Statuses: CLEAR 94 to 105,
  BLOCKED BY HUMAN 2 to 10, HUMAN-GATED 11 to 14.
- Capabilities affected: `part-supply-model` (distributor crawlers, review kit, audit) and
  `microelectronics-elt` (manufacturer crawlers). `microelectronics-source-terms-review` now
  shares vendor dossiers with `supply-source-terms-dossiers`.
- Next ready tasks: `supply-model-contracts` (agent) and `provide-supply-source-access` (human,
  not blocked).
