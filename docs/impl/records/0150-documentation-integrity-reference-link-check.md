# Reference link check

## Work contract

```markdown
#### reference-link-check

A document can link a missing file or heading by reference, and the link check does not notice.

- Serves: `documentation-integrity` --
  [Documentation and planning integrity](../design/spec.md#documentation-and-planning-integrity)
- Agent status: CLEAR
- Dependencies: [Record 0149](records/0149-documentation-integrity-record-index-check.md), discovered
  work D-1. Observed: a document with `[x][ref]` and `[ref]: missing.md` passes
  `make lint-doc-links`, and an inline link to the same file does not. `part-supply-model.md`,
  `ingestion-engine.md` and the records index link project files by reference.
- User-visible outcome: A reader can follow every project link in the documentation, in either form.
- Scope boundary: Relative reference links and their definitions in the checked documents. External
  links stay unchecked.
- Data and artifact paths: `src/kn/quality/doc_links.py`, `src/kn/quality/record_index.py`,
  `tests/quality/`.
- Execution path: Add failing fixtures for a definition with a missing file, one with a missing
  heading and a reference without a definition. Then resolve references in `doc_links.py` and let
  `record_index.py` use the same rule for its rows.
- Acceptance gates: Each fixture gives a finding with the document and line. Bracketed text that is
  not a link, and text in fenced code or a code span, gives none. The current documentation passes, and
  one module holds the reference rule. `make ci` passes.
- Documentation target: [Development guide](../guide/development.md).
```

The work started from revision `2f9438d`.

## Failure cases

The tests are in `tests/quality/test_doc_links.py` unless another file is named. Each finding gives the
document and the line.

- Order and time: a definition can stand before or after its references. When a label is defined twice,
  the first definition is the one that readers follow, and both targets are checked.
- Recovery: does not apply. The check reads files and writes nothing.
- Bad input:
  - A definition with a missing file or a missing heading is reported once at its own line, with or
    without a reference to it.
  - A full or collapsed reference without a definition is reported.
  - A definition in a list or a quotation, with a title, in angle brackets or with its target on the
    next line is checked.
  - A line that looks like a definition but continues a paragraph defines nothing, so its reference is
    reported.
  - A task box, a single bracketed word, an index expression, a footnote, escaped brackets, and text
    in a comment, a code span, indented code or either kind of fence give no finding.
  - External definitions stay unchecked.
  - A reference in underscore emphasis is reported. Added after the task review.
  - An index row that links by reference follows the same rule: `tests/quality/test_record_index.py`.
- Scale: each document is parsed once per run. The repository test covers all current documents.

## Implementation and decisions

- `src/kn/quality/doc_links.py` reads each document with `markdown-it-py`, which
  `markdown_format.py` already uses. Definitions, code, comments and nesting follow the rendered
  document, so no second set of patterns has to imitate them.
- A definition is checked once at its own line. References to it add no further findings.
- Markdown shows a reference without a definition as text, so the parser gives no link for it. One
  added rule marks `[text][label]` and `[label][]`. A single `[word]` is not reported, because
  nothing tells it from bracketed text.
- Brackets directly after a word count as an index, as in `matrix[0][1]`. A real reference that
  follows a word without a space and has no definition is therefore not reported. The development
  guide says so.
- Inline links go through the same parser, because the gate excludes code spans. This also covers inline
  links with a title or with brackets in their text, which the old pattern missed.
- `record_index.py` resolves its rows with `definitions` and `link_targets`. The old row rule took
  the last of two definitions with one label, and readers follow the first. The fence helper moved
  there, because the link check no longer uses it.
- Record 0037 opened a fence with four backticks and closed it with three, so the whole page showed as
  code. The opening now has three, which keeps its two later links under the check.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: an unclosed fence hides the rest of a page, and no check reports it. Record 0037 passed `make ci` in that state. Affects `documentation-integrity` | Task `markdown-fence-rule` |
| D-2: `markdown_sections.py`, `plan_model.py`, `research_register.py` and `record_index.py` each toggle on three backticks. In a probe, links to headings inside a `~~~` fence and inside a nested fence passed `doc_links.py`, although the page shows no such headings. Affects `documentation-integrity` | Task `markdown-fence-rule` |
| D-3: from the task review, one paragraph with 8,000 undefined references takes 18 s to check. Affects `documentation-integrity` | Dropped: all current documents together take under 1 s, and no document comes near this |

## Acceptance evidence

Status: accepted.

Against a stub with the old behavior, the cases for broken definitions and undefined references failed.
In copies of the project, each of 25 single changes to the rule made a test fail. After the review fix,
so did four changes to the index pattern.

| Gate | Evidence |
| --- | --- |
| Each fixture gives a finding with the document and line | `test_a_broken_definition_is_reported_once_at_its_line` for a missing file and heading, and `test_a_reference_without_a_definition_is_reported` |
| Text that is not a link, fenced code and code spans give none | `test_text_that_is_not_a_project_link_is_ignored` and `test_inline_code_and_titled_links_follow_the_rendered_document` |
| The current documentation passes | `make lint-doc-links` gives no finding. The old and new checks read the same 1,764 inline links, and the new one also reads 22 definitions |
| One module holds the reference rule | `record_index.py` has no link pattern of its own |
| `make ci` passes | 3,607 unit tests and no findings, after the review fix |

`make ci-task` passed on the same tree with 293 selected tests.

Not run: `make ci-local`, which the group audit owns; `make test-inventree` and `make ci-release`, because
no adapter or storage changed and no gate names them.

## Task review

Reviewer: a fresh subagent, model `claude-opus-5-6`, on the uncommitted tree over `2f9438d`. First verdict:
fail, with one major finding. The same reviewer rechecked the fixes. Verdict: pass.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | major | `_[text][nowhere]_` gave no finding, because the emphasis mark counted as a word before an index | Fixed, starting from two failing cases |
| R-2 | minor | Adjacent brackets in prose, such as `[a-z][0-9]`, are reported as an undefined reference | Accepted: the syntax is that of a reference. The development guide says to use a code span |

## Handoff

`markdown-fence-rule` owns the discovered work. No other work remains.

Plan: `reference-link-check` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. `markdown-fence-rule` takes its place in both. Before: 170 tasks,
148 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=133, HUMAN-GATED=13, RUN NEEDED=15. After: the same
counts. Priority agent task: `markdown-fence-rule`.

Registry: `documentation-integrity` keeps its status `shipped`.
