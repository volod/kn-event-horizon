# Open source approval implementation audit

## Work contract

```markdown
#### open-source-approval-implementation-audit

The owner decides from the dossiers, so a misread licence would become an approved collection.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Dependencies: The accepted
  [record 0231](records/0231-microelectronics-elt-microelectronics-source-terms-review.md), the
  [dossiers](current/microelectronics-domain.md#source-dossiers) and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks. Some pages did
  not open: the legal notice of EUR-Lex, the licence page and `robots.txt` of legislation.gov.uk
  (maintenance), and the API pages of the Federal Register. Their dossier lines rest on a search
  result or another page.
- User-visible outcome: The owner gets a checked decision sheet. The audit record gives every check a
  result and every finding a disposition.
- Scope boundary: Focus: permissions against the cited text; automated access and raw retention; the
  claim that no account is needed; request budgets against published limits; catalogue states; product
  classes without a source. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, `docs/impl/plan.md`, and the
  task record.
- Execution path: Read the cited terms again without the dossier, then compare the route, the
  retention and the budget. Work through the audit checks that apply to documents. Try the pages that
  did not open again, without any way around a refusal.
- Acceptance gates: Each page that did not open is read and its dossier line confirmed or corrected,
  or the line says unknown and keeps export `owner_private`. Every route and retention statement is
  confirmed by its cited text or changed to unknown. Every finding has a severity, evidence, and a
  disposition, and no `blocker` is accepted. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).
```

The group is one task, [record
0231](0231-microelectronics-elt-microelectronics-source-terms-review.md). It started from revision
`6ab2f06`. Its commit `3aec118` also holds the direct request of [record 0232](0232-adhoc-vendor-search.md).

## Implementation and decisions

Each cited page was fetched again with a plain client and read before its dossier. A script compared
every quotation of the dossiers with the fetched texts. No data endpoint was called.

- **Routes that a text supports come first.** MLPerf Tiny uses the documented archive endpoint of GitHub.
  The Federal Register uses the bulk files of GPO, because its own API documentation stays closed.
- **Unknown stays unknown.** The United Kingdom moves from "approve after the licence page is read" to
  "hold". Its site was down twice.
- **The owner sees the inferences.** The decision sheet lists them in one table, because an approval
  accepts them.
- **NXP documents are for a person.** One sentence of its terms can bar an AI system. This is a proposal
  on the decision sheet, and the owner decides it in `authorize-microelectronics-sources`.

### Pages that did not open in the review

| Page | Result of the audit | Dossier line |
| --- | --- | --- |
| EUR-Lex legal notice | Opened (HTTP 200) | Reuse confirmed, export `permitted` |
| `legislation.gov.uk`, licence and `robots.txt` | HTTP 503, site down | Unknown, export `owner_private` |
| API pages of `federalregister.gov` | Access notice with a captcha | Unknown and not used. Bulk files of GPO instead |
| `www.nxp.com` with a plain client | Opened. All quotations confirmed | Corrected |
| `www.sparkmicro.com` with a plain client | Opened. Quotation confirmed | Corrected |
| `www.melexis.com` | HTTP 403 | Blocker stays |
| `zakon.rada.gov.ua/robots.txt` | HTTP 403, read in the review | No route, as before |

No refusal was worked around.

## Audit checks

| Check | Result |
| --- | --- |
| Implementation validation | The gates of record 0231 hold after the corrections below. Every source has a dossier or a blocker. 24 sources are `investigating`, counted from the lifecycle file |
| Specification conformance | No source needs an account, a login or a saved page for its proposed route. The class table matches the seven comparison profiles. No class without a source is hidden |
| Design scope | The host lists and redirects of an approval are expensive to change later, because each change needs the owner again. A-2 corrected one before the approval |
| Corner cases | A site that is down, a page that redirects to a captcha, a server that answers only sometimes, a moving branch, and a document with parts of a third party. Each has a line in its dossier. Input, concurrency and rebuild do not apply, because nothing is collected |
| Best practices | Permissions cite a text or are marked as an inference. Requests named no person and no project |
| Debt | None. The Markdown checks cover `domains/` since record 0231 |

Budgets against published limits: Crossref allows one request a second, and the sample sends one in two.
arXiv allows one in three seconds, and the reserve sends one in five. GitHub allows 60 requests an hour,
and the sample has 10. legislation.gov.uk allows 3,000 in five minutes, and the sample has 10. The other
sources publish no limit.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| A-1. `trade-policy.md`, European Union | Minor. The reuse of EU acts rested on a search result. The notice now opened and confirms it. The Publications Office names no conditions for CELLAR | Fixed: cites the notice. The step to CELLAR is marked as an inference |
| A-2. `mlperf-tiny.md`, GitHub | Major. The dossier said that the policies forbid "only" excessive bulk activity. Section 7 of them names research and archiving as the permitted uses of information. The download address was undocumented and the redirect was missing, so an approved run would have stopped. Root cause: a policy was read for prohibitions only | Fixed: documented API route, both hosts, 10 requests, permission marked as an inference. The gate of `microelectronics-source-mlperf-tiny` names the commit |
| A-3. `mlperf-tiny.md`, results | Major. The dossier left out the footnote, the compatible versions, the power rule and the wait of two weeks. A dashboard would have shown results against the guidelines. Same root cause as A-2 | Fixed in the dossier. Gates in `microelectronics-source-mlperf-tiny` and `microelectronics-comparison-dashboards` |
| A-4. `cordis.md` | Major. The sentence "CC0 metadata + CC BY 4.0 text" is about the bulk datasets, and the dossier used it for SPARQL. The legal notice covers only editorial content. Root cause: a quotation without its subject | Fixed: marked as an inference, objectives stay private until the sample shows their licence. Gate in `microelectronics-source-cordis` |
| A-5. `curated-only-manufacturers.md` | Major. The terms of Blumind also bar links to its content from another website, and those of NanoXplore name "use". Both were missing, and for LYNRED the same kind of clause led to exclusion | Fixed: no published link for Blumind, and the weak base for NanoXplore is on the decision sheet |
| A-6. `trade-policy.md`, United Kingdom | Major. The licence and `robots.txt` are unread, but the sheet said "approve after". An approval could have started a run against an unread file | Fixed: the lines say unknown, the sheet says hold. `target-market-policy-observations`: no UK request before both are read |
| A-7. `trade-policy.md`, Federal Register | Major. Account need and limits of the API rested on a search result, with export `permitted` | Fixed: bulk files of GPO, whose guide was read. `target-market-policy-observations`: no request to the API before its documentation is read |
| A-8. `nxp.md` | Minor. The quotations hold. The dossier left out the second sentence of the AI clause, and the server now answers a plain client | Fixed. `microelectronics-curated-datasheets`: an agent reads an NXP document only if the owner decides so. `supply-crawler-nxp` corrected |
| A-9. `cologne-chip.md`, `raspberry-pi.md` | Minor. The imprint of Cologne Chip has the heading "Terms of Use / Disclaimer", and the dossier said that there are none. The Raspberry Pi datasheets contain parts of Synopsys and Arm, which the licence cannot cover | Fixed. The RP2040 datasheet was opened and has the same licence page |
| A-10. `microelectronics-lifecycle.yaml`, `vendors.yaml` | Minor. Two registration notes and the basis of the NXP terms repeated the old state | Fixed: notes and basis corrected, local database rebuilt |
| A-11. `src/kn/engine/profile.py`, `http_profile` | Major (review R-1). A sample follows no redirect, and MLPerf Tiny, Raspberry Pi and the `robots.txt` of CELLAR redirect. Expected: an approved sample runs. Observed: `allow_redirects` is always false, so each ends as `permission_denied`. Root cause: the routes were checked against the terms and not against the engine | `permitted-file-capture`: a sample follows a redirect to a host that the decision names, and refuses any other |
| A-12. `raspberry-pi.md` | Major (review R-2). The redirect passes `pip.raspberrypi.com`, which the host list missed. Two files need 9 of the 10 requests. Same root cause as A-11 | Fixed: three hosts, 15 requests. Confirmed with header requests for both files |
| A-13. `decision-sheet.md`, question 1 | Major (review R-3). NXP permits only personal non-commercial use, as ams OSRAM does, but was approved without that condition | Fixed: question 1, both answers, the proposal and the loss of `C03` and `C06` name it |
| A-14. `crossref.md` | Major (review R-4). The field `updated` is no valid value of `select`. Same root cause as A-11 | Fixed: `deposited`. A script found all eleven fields in the list of the publisher |
| A-15. `trade-policy.md` | Minor (review R-5, R-8). Hosts, redirects and content types were missing, and UK retention was stated with an unknown licence | Fixed: each proposed route states them, and UK retention is unknown |
| A-16. `curated-only-manufacturers.md`, `mlperf-tiny.md` | Minor (review R-6, R-7). Teledyne also bars links, and two MLPerf rules were missing. Same root cause as A-2 | Fixed in both dossiers |
| A-17. `nxp.md`, `decision-sheet.md` | Minor (recheck R-9), caused by the fix of A-13. The dossier of NXP did not state the condition of the sheet, and question 1 did not say that NXP and ams OSRAM permit only personal use | Fixed in both |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Each page that did not open is read, or its line says unknown with export `owner_private` | The table of pages above. The UK line says unknown. The Federal Register API says unknown, and no route uses it |
| Every route and retention statement is confirmed or unknown | Each cited page was read again. A script compared the quotations. Those that it did not find are broken by a line or belong to pages of Infineon, Mouser and ST, which `supply-source-terms-dossiers` confirms. Inferences are marked and listed for the owner |
| Every finding has a severity, evidence and a disposition, and no blocker is accepted | A-1 to A-17. No blocker was found |
| `make ci` passes with the scheduled tasks in the plan | Passed as part of the group gate, on the tree without the audit |

- The parts of `make ci-release` passed on the final content, started as two runs at the same time with
  `PYTEST_SHARE` 70 and 30: `make ci-local` (3,276 unit tests, 770 database tests, the recovery history
  and the SKOS exports), and `make release-heavy` with `make test-inventree` (21 and 33 tests). The
  literal command was not run. `make plan-status` reports that the recorded pass covers the content.
- `make db-rebuild`: passes. The local catalogue shows 24 sources as `investigating`.
- No new test. The fixes change documents and notes, and no data rule or public contract.

## Task review

Range: `6ab2f06` to the working tree. Reviewer: a fresh subagent, model claude-opus-5-6. Final verdict:
pass, after one recheck.

1. The review failed with R-1 to R-8. The reviewer had printed both records in full before its verdict,
   which the guide does not allow, and said so. Each finding was reproduced before its fix.
2. The recheck closed R-1 to R-8, with R-1 as planned work, and found R-9. It passed.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | major | A sample follows no redirect, and three routes need one. `http_profile` with an allowlisted redirect gives `allow_redirects` false | Scheduled in `permitted-file-capture`, A-11 |
| R-2 | major | The host list of Raspberry Pi misses `pip.raspberrypi.com` | Fixed, A-12 |
| R-3 | major | NXP is approved without the condition of question 1 | Fixed, A-13 |
| R-4 | major | Crossref does not accept the field `updated` | Fixed, A-14 |
| R-5 | minor | The trade-policy routes state no hosts or content types | Fixed, A-15 |
| R-6 | minor | The ban of Teledyne on links is missing | Fixed, A-16 |
| R-7 | minor | Two MLPerf rules are missing | Fixed, A-16 |
| R-8 | minor | UK retention is stated with an unknown licence | Fixed, A-15 |
| R-9 | minor | The NXP dossier lacks the condition of the sheet | Fixed, A-17 |

## Handoff

- Next: the owner decides in `authorize-microelectronics-sources`, which waits for nothing else.
- Extended tasks: `permitted-file-capture` (A-11), `microelectronics-source-mlperf-tiny` (A-2, A-3),
  `microelectronics-comparison-dashboards` (A-3), `microelectronics-source-cordis` (A-4),
  `target-market-policy-observations` (A-6, A-7), `microelectronics-curated-datasheets` and
  `supply-crawler-nxp` (A-8). No new task.
- Counts before: 218 tasks, 194 agent and 24 human. Counts after: 217 tasks, 193 agent and 24 human.
  Affected capability: `microelectronics-elt`, which stays planned.
