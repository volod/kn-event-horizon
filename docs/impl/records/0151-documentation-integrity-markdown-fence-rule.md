# Markdown fence rule

## Work contract

```markdown
#### markdown-fence-rule

A document can hide its own text in a code fence that never closes, and a link can point to a heading
that is only an example in code, without any check noticing.

- Serves: `documentation-integrity` --
  [Documentation and planning integrity](../design/spec.md#documentation-and-planning-integrity)
- Agent status: CLEAR
- Dependencies: [Record 0150](records/0150-documentation-integrity-reference-link-check.md), discovered
  work D-1 and D-2. Observed: a fence that opens with four backticks and closes with three turns the
  rest of a page into code, and `make lint-md` passes. A link to a heading inside a `~~~` fence, or
  inside a fence of four backticks that holds one of three, also passes.
- User-visible outcome: A reader sees every page as its author meant it, and each heading link lands
  on a heading that the page shows.
- Scope boundary: Fenced code in the checked documents, the plan, the closed-research register and the
  records index. Other Markdown syntax is out of scope.
- Data and artifact paths: `src/kn/quality/markdown_sections.py`, `src/kn/quality/plan_model.py`,
  `src/kn/quality/research_register.py`, `src/kn/quality/record_index.py`,
  `src/kn/quality/doc_links.py`, `tests/quality/`.
- Execution path: Add failing fixtures for an unclosed fence, a heading in a `~~~` fence and a heading
  in a nested fence. Then give the fence rule one owner, and let the four modules that each toggle on
  three backticks use it.
- Acceptance gates: An unclosed fence gives a finding with the document and the line where it opens.
  A link to a heading in either kind of fence, or in a nested one, is a missing anchor. The plan,
  register and index checks ignore the same fenced text. The current documentation passes, and one
  module holds the fence rule. `make ci` passes.
- Documentation target: [Development guide](../guide/development.md).
```

The work started from revision `2f1b92b`.

## Failure cases

- Order and time: does not apply. Each check reads the files once and keeps no state.
- Recovery: does not apply. The checks write nothing.
- Bad input, with the tests in `tests/quality/test_markdown_fences.py` unless another file is named:
  - A fence of either kind that never closes gives one finding with its document and opening line, also
    without a final newline, in a list or in a quotation, and with a shorter or other closing mark:
    `test_doc_links.py`.
  - A link to a heading in a backtick, tilde or nested fence is a missing anchor: `test_doc_links.py`.
  - A closed fence, inline code at the start of a line, and a fence mark in indented code or in a
    comment open no fence, and the headings after them stay visible.
  - A fence in a comment or other raw HTML gives no headings, as before. The text around it stays
    readable for the checks, so an open comment cannot hide the rest of the plan, the register or the
    index. Added after the task review.
  - A fenced task, field, malformed heading, date or registry row is not read from the plan or the
    specification, also when the fence interrupts a wrapped field: `test_plan_model.py` and
    `test_plan_integrity.py`.
  - A fenced section or part is not read from the register: `test_research_register.py`.
  - A fenced row or next sequence is not read from the index, and a comment mark in a fence does not
    hide the rows after it: `test_record_index.py`.
  - A form feed or another Unicode line separator does not shift the lines.
- Scale: each check parses only the blocks of a document, and the same text once.
  `test_every_repository_task_has_a_brief` reads the plan for every open task.

## Implementation and decisions

- `src/kn/quality/markdown_fences.py` is the one owner of the rule. It takes the fences from
  `markdown-it-py`, which the link check and the formatter already use, so lists, quotations, indented
  code and nested fences follow the rendered document. `without_fences` blanks fenced lines and keeps
  the line numbers, and `unclosed_fences` gives the opening lines.
- The link check reports the open fence, because it reads every checked document, including the plan,
  the register and the index. `make lint-md` and `make lint-doc-links` both run it.
- `plan_integrity.py` and the registry reader in `plan_model.py` had no fence rule at all. They are part
  of the plan check, so they use the shared one too. A date or the word for finished work inside a fence
  in the plan is therefore no longer a finding.
- The index check now removes fences before comments, because a comment mark in a fence hid the rows
  after it.
- Lines end only at a newline, as in the parser. The former `splitlines` also ended them at a form feed.
- The first version parsed the plan again for each brief, and the test for all briefs rose from 2 s to
  31 s. The result is now cached by text.
- The final line of the link check reads `finding(s)`, because an open fence is not a broken link.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: a comment that never closes hides the rest of a page, and a link to a heading in a comment passes. In a probe, both gave no finding in `make lint-doc-links`. Affects `documentation-integrity` | Dropped in [record 0152](0152-adhoc-task-growth-control.md): no current document has a comment block. Reopen when one is added |
| D-2: `documentation_files` skips six written pages under `contracts/` and `domains/`. In a probe their links all have targets, but three lines are too long and nothing would report a later broken link. Affects `documentation-integrity` | Dropped in [record 0152](0152-adhoc-task-growth-control.md): no link there is broken. Reopen when one breaks |

## Acceptance evidence

Status: accepted.

Against a stub with the old rule, 40 new cases failed. In copies of the project,
each of 13 single changes to the rule or its users made a test fail. Over 130,000 random documents, the
rule agreed with a separate reading of the closing lines and never moved a line.

| Gate | Evidence |
| --- | --- |
| An unclosed fence gives a finding with the document and line | `test_an_unclosed_fence_is_reported_where_it_opens`, and `test_an_unclosed_fence_is_found_at_its_opening_line` for lists, quotations and other closing marks |
| A link to a heading in either kind of fence, or a nested one, is a missing anchor | `test_a_link_to_a_heading_in_code_is_a_missing_anchor` |
| The plan, register and index checks ignore the same fenced text | `test_every_kind_of_fence_hides_its_tasks`, `test_fenced_plan_text_is_not_checked`, `test_fenced_registry_rows_and_headings_are_not_parsed`, `test_every_kind_of_fence_hides_sections_parts_and_tasks` and `test_every_kind_of_fence_hides_its_rows_and_sequence` |
| The current documentation passes | `make lint-doc-links` and `make lint-spec-plan` give no finding |
| One module holds the fence rule | Only `markdown_fences.py` finds fences in `src/` and `scripts/` |
| `make ci` passes | 3,667 unit tests and no findings, after the review fixes |

`make ci-task` passed on the final tree. A changed help line in the `Makefile` widened it to the full
suite: 3,667 unit tests, 339 database tests, the isolated
recovery history and the Jena check.

Not run: `make test-inventree` and `make ci-release`, because no adapter or storage changed and no gate
names them.

## Task review

Reviewer: a fresh subagent, model `claude-opus-5-6`, on the uncommitted tree over `2f1b92b`. First
verdict: pass, with two minor findings. The same reviewer rechecked the fixes three times. Two rechecks
added minor findings, and the third found none. Verdict: pass, with no finding open.
The reviewer opened this record before the first verdict, when it held only the contract and the
failure cases.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | The plan, specification and register checks skipped all comments and raw HTML, so an open comment hid the rest of the plan without a finding | Fixed, starting from seven failing cases: only fences are blanked |
| R-2 | minor | The development guide said that no check reads fenced text, but it counts as the content of a register part | Fixed |
| R-3 | minor | The last line of an unclosed fence in raw HTML stayed visible as a heading | Fixed, starting from two failing cases: only a line that ends the comment stays |
| R-4 | minor | No test noticed a wrong start line for a fence in raw HTML | Fixed with a case that has text before the comment |
| R-5 | minor | After the fix of R-3, a comment that ends on the opening line of a fence lost its end mark, and the index check then found no table | Fixed, starting from a failing case |

## Handoff

No work remains in this task. The two tasks that it first added were dropped in
[record 0152](0152-adhoc-task-growth-control.md).

Plan: `markdown-fence-rule` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. At its acceptance two new tasks took its place in both. Before:
170 tasks, 148 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=133, HUMAN-GATED=13, RUN NEEDED=15. After:
171 tasks, 149 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=134, HUMAN-GATED=13, RUN NEEDED=15.
Priority agent task: `open-comment-check`.

Registry: `documentation-integrity` keeps its status `shipped`.
