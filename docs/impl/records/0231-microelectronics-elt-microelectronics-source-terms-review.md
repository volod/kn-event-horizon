# Microelectronics source terms review

## Work contract

```markdown
#### microelectronics-source-terms-review

Microelectronics sources need documented terms before sampling, and the owner can decide on all open
ones at once only when they are described in the same way.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public documentation of the [open sources of the first
  wave](../design/domains/microelectronics.md#sources): MLPerf Tiny results, CORDIS datasets, open
  publication metadata, the manufacturers NXP, Bosch Sensortec and Sensirion, the other manufacturers
  of the vendor watchlist, and official trade-policy publications for target markets. The
  [coverage licence findings](current/part-supply-model.md#licence-findings) record the vendor terms
  already read. The Sensirion terms of sale are unread. Distributor, STMicroelectronics and Infineon
  terms belong to `supply-source-terms-dossiers`.
- User-visible outcome: A dossier for each source states whether it works without an account, the
  permitted route, which raw bytes KN may keep locally and for how long, the redistribution and
  export rights, the rate limits and a proposed request budget. One decision sheet lists all sources
  for the owner, including the proposed
  [watch topics](../design/domains/topic-watches.md#first-topics-to-review) each source could cover.
  Catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoint is called. A source that needs an account, a
  login or a page saved by the owner is listed with that reason and waits for `supply-crawlers`.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template. Propose manufacturers that cover the product classes of
  the comparison profiles, and name the classes that stay without an open source.
- Acceptance gates: Each source has a dossier or a blocker. Raw retention is stated apart for pages,
  documents and datasets. Each permission cites the text that grants it, and an inference is marked
  as one. Prohibitive vendor terms move that vendor to curated datasheet observations or exclusion.
  Each priority topic names a candidate open source and its proposed
  [search terms and concept references](../design/domains/topic-watches.md#how-to-use-the-terms) or
  states the coverage gap.
- Documentation target: A new `current/microelectronics-domain.md` page listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

The result is the set of [dossiers](../current/microelectronics-domain.md#source-dossiers) with one
decision sheet. Only terms, licence, `robots.txt` and documentation pages were read on 2027-01-02.
No search, product list or dataset was requested. One datasheet, of the RP2350, was opened because
its licence stands inside it.

- **Crossref before arXiv.** Both are free and open. The arXiv query API is barred by `robots.txt`,
  and its other interface cannot select by phrase or leave out names.
- **CORDIS through SPARQL.** The publisher names it for automated access. The bulk files stay a
  second route.
- **No exception to `robots.txt`.** Each needed source has a permitted route without one, so the
  rule of the specification stays and no question to the owner was necessary.
- **Raspberry Pi added.** The task asks for manufacturers that cover the product classes. No watchlist
  manufacturer offers microcontroller documents under an open licence.
- **Private copies are an inference.** For Bosch Sensortec, Sensirion and Cologne Chip no text
  grants them. The decision sheet asks the owner about the use of KN and states what each answer
  changes. That decision belongs to the open task `authorize-microelectronics-sources`.
- **Catalogue states.** 24 sources moved to `investigating`. Seven of them are new registrations.
  Blocked and excluded sources stay `candidate`, because a rejection is final and belongs to the
  owner.

### Pages that did not open

| Page | Result | Effect |
| --- | --- | --- |
| `www.melexis.com` | HTTP 403, bot check | Blocker |
| `www.nxp.com` with a plain client | HTTP 404 with an error code. A page reader opened the terms | Curated route |
| `www.sparkmicro.com` with a plain client | Connection closed. A page reader opened the terms | Curated route |
| EUR-Lex legal notice | HTTP 202 without content | Reuse of EU acts unconfirmed |
| `www.legislation.gov.uk` | HTTP 503, maintenance | Licence name unconfirmed |
| API pages of `federalregister.gov` and `ecfr.gov` | Redirect to an access notice with a captcha | Limits unknown |
| `laws-lois.justice.gc.ca` | HTTP 403, security check | The GitHub repository of the department is the route |
| CORDIS dataset page on `data.europa.eu` | Drawn by script, HTTP 403 for the page reader | Address of the bulk files unknown |
| `www.canadasemiconductorcouncil.com` | Connection refused | No manufacturer, not needed |

No refusal was worked around.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1. CORDIS route, `plan.md` | The plan used the bulk files. `robots.txt` bars `/data/`, and the guide of the publisher confirms it. If the files are there, the run ends as `permission_denied`, and the MVP loses its projects | `microelectronics-source-cordis`: uses SPARQL, and no request goes to a barred path |
| D-2. Publications, `plan.md` | The plan promises organizations and forbids author names. Crossref states institutes only inside the author field. Both cannot hold | `microelectronics-source-publications`: publisher and funders, institutes only if the owner permits the field. Question 2 of the decision sheet |
| D-3. `src/kn/engine/profile.py`, `http_profile` | A run admits one `http_json` endpoint, also for sampling. The tasks that add keys, pages and files did not say that sampling takes them. Each crawler would stop at its approved sample | `keyed-request-templates`, `html-page-acquisition` and `permitted-file-capture`: each has a gate for a run under a sampling authorization |
| D-4. `docs/impl/current/part-supply-model.md` | The channel table said "not located" and `unknown` for Bosch Sensortec. The matrix says read and `restricted`. A hand-written copy was not updated | Fixed: the table equals the matrix for Bosch Sensortec and Sensirion. Compared by script |
| D-5. `tests/sources/test_catalogue.py` | The test of the space leads counted agent registrations of all domains, so any other domain broke it | Fixed: limited to space. A new test refuses an agent decision beyond `investigating` in every domain. `tests/sources` passes |
| D-6. Policy dossier | Three official pages did not open, so their lines rest on a search result or another page | `open-source-approval-implementation-audit`: reads them again, or the line says unknown and export stays private |
| D-7. Melexis, `V19` | The site refuses programs, so its terms are unread | `provide-supply-source-access` lists the pages, and `supply-source-terms-dossiers` writes the dossier |
| D-8. Ukraine as a target market | `robots.txt` of both parliament hosts bars the agent, although the portal offers an API | `target-market-policy-observations`: shows Ukraine as missing coverage |
| D-9. NXP crawler, `plan.md` | The terms permit no copy for KN, and the server refused a plain client | `supply-crawler-nxp`: closes without a request if the owner agrees with the curated route |
| D-10. Record 0083 | It linked the heading of this task, which leaves the plan | Fixed: links this record. `make lint-doc-links` passes |
| D-11. `src/kn/quality/doc_links.py`, `Makefile` | The Markdown checks read `docs/` only. A broken link or a long line in a dossier passed `make ci` | Fixed: `domains/` is included, and `domains/README.md` was wrapped. A planted broken link in a dossier failed `make lint-doc-links`, and the check passes without it |
| D-12. `docs/design/domains/microelectronics.md`, `docs/design/spec.md` | The source table named CORDIS bulk files and arXiv as routes, which the evidence of D-1 and D-2 rules out | Fixed: SPARQL for CORDIS, Crossref with arXiv in reserve. `make lint-md` passes |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Each source has a dossier or a blocker | Every first-wave source, every watchlist manufacturer and six policy publications are in the dossiers or in `blocked-sources.md` |
| Raw retention apart for pages, documents and datasets | A row for each in every dossier with a rights table. The common rules of `curated-only-manufacturers.md` and `trade-policy.md` state them for their sections |
| Each permission cites its text, an inference is marked | Column "Basis" of each rights table |
| Prohibitive terms move the vendor | Seven manufacturers are curated only. Two are excluded |
| Each priority topic has a source, phrases and concepts, or a gap | `watch-topics.json`, eight watches for four topics. Each concept ID was found in the vocabulary seed |

- `make ci-task`: 3,312 tests passed. Static checks passed. The two design rows of D-12 changed
  after it, and only the document checks ran again.
- `make db-upgrade`: passes. The local catalogue shows the new states.
- Quotations: a script compared 49 quoted parts with the saved pages. 42 match. The other seven come
  from a page reader, a search result or the coverage study, and their dossiers say so.
- Not run: `make ci-release` and heavy tests. They belong to the group audit, and no heavy test changed.
- Independent review: none. This task is no group audit.

Counts before: 219 tasks, 195 agent and 24 human. Counts after: 218 tasks, 194 agent and 24 human. Affected
capability: `microelectronics-elt`, which stays planned.
