# Digest display policy

## Work contract

```markdown
#### digest-display-policy

Operator lines print full 64-character digests that nobody reads, and the contract golden lines
change on every contract edit.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: [Record 0124](records/0124-adhoc-compact-key-study.md) states the display policy.
- User-visible outcome: `kn contract lint` and `kn contract compile` human lines name each
  contract and version without its digest, and `--json` keeps the full digest. InvenTree probe,
  capture and upgrade lines show a 12-character digest prefix. Values an operator types back as
  input stay complete.
- Scope boundary: Human message templates in both locales, their renderers and golden fixtures.
  JSON output, stored values, manifests and receipts keep full digests. No prefix input resolution.
- Data and artifact paths: `src/kn/i18n/`, `tests/i18n/`, `tests/e2e/fixtures/cli.json`.
- Execution path: Add failing regressions that these human lines carry no 64-hex value and that
  JSON output still does. Then change `cli.contract_ok`, `cli.inventree_probe`,
  `cli.inventree_captured` and `cli.inventree_upgrade` through one shared abbreviation helper.
- Acceptance gates: The contract golden lines carry no digest, and a contract edit no longer
  changes them. In both locales the probe, capture and upgrade fixtures show exactly the first 12
  lowercase hexadecimal characters of each display-only digest. `--json` output and values an
  operator types back keep the full digest, and a displayed abbreviation is refused as command
  input. Both locale catalogs pass their checks. `make ci` passes.
- Documentation target: [Data contracts](current/data-contracts.md) and
  [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Priority
agent task: `digest-display-policy`. Work started from revision
`090f003d8f6c8cee54066cc88488f81b80818be3`. Dependency met: record 0124, decision 5, states the
display policy.

- Order and time: A contract edit changes its digest but must not change its human line. Test:
  `test_a_contract_edit_does_not_change_its_human_line`.
- Recovery: Human lines change no stored state. `--json` output of `kn contract lint` and of the
  probe, capture and upgrade results still carries the full 64-character digest. Tests:
  `test_contract_lines_carry_no_digest_and_json_keeps_it`,
  `test_inventree_lines_show_a_prefix_and_json_keeps_the_digest`.
- Bad input: The abbreviation helper refuses a value that is not a full lowercase 64-hex digest,
  so it never shortens an arbitrary string or an already shortened one. A displayed 12-character
  prefix written into a profile's `schema_digest`, the value an operator types back after a probe,
  is refused by `kn inventree profile`. Tests: `test_display_digest_refuses_a_non_digest`,
  `test_a_displayed_prefix_is_refused_as_profile_input`.
- Scale: Every registered contract appears in the lint and compile goldens; the line length no
  longer grows with the digest. Test: `test_cli_golden_paths` with the refreshed
  `tests/e2e/fixtures/cli.json`.

## Implementation and decisions

`kn.i18n.display.display_digest` is the one abbreviation helper. It returns the first
`DISPLAY_DIGEST_LENGTH` (12) characters of a full lowercase SHA-256 digest and raises `ValueError`
for anything else, so it never shortens an arbitrary or an already shortened value.
`kn.i18n.inventree_output` passes the probe, capture and upgrade results through `_shown`, which
copies the result with the digest abbreviated; the result that `--json` serializes is unchanged.

`cli.contract_ok` is now `Contract {contract_id} {version}`, and `kn.i18n.output` passes only those
two values. The `contract-lint` and `contract-check` cases in `tests/e2e/fixtures/cli.json` lost
their digests; the rewrite kept the fixture's key order, so the diff is those two lines. The three
InvenTree goldens are in `tests/i18n/goldens.json`.

Typed-back values: a profile's `schema_digest` is the value an operator copies after a probe. Its
existing pattern refuses the 12-character prefix with `E_CONTRACT` at `$/schema_digest`. No command
takes a contract digest, and `kn inventree schema diff` takes an API version or a file path.

Both locales: the CLI is English only, ignores `KN_LOCALE`, and `compare_catalogs` refuses `cli.*`
keys in the Ukrainian catalog ([localization](../current/localization.md)). The gate is met by
running each regression under `KN_LOCALE=en` and `uk`, which give the same English line, and by
the catalog check passing for both catalogs. No Ukrainian template exists to change.

`docs/design/identifiers.md` named this task for human output; it now links the current-state
sections that describe the policy.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| SATCOM and book human lines print full 64-hex package identities: `cli.validated`, `cli.imported`, `cli.already_imported`, `cli.satcom_fetched`, `cli.satcom_not_modified` (`import_id`) and `cli.book_ok` (`snapshot_identity`). Outside the four keys this task names. Capability: data contracts, book sources | Forward task `package-identity-display` in `compact-keys`, accepted in [record 0130](0130-data-contracts-package-identity-display.md) |

## Acceptance evidence

Status: accepted.

- Failing first: with only the helper added, `uv run pytest tests/i18n/test_digest_display.py`
  failed the contract, contract-edit and six InvenTree line cases (old full digests in the lines).
- `uv run pytest tests/e2e/test_cli.py tests/interchange/inventree tests/i18n tests/contracts`:
  exit 0. Skipped: live InvenTree stack tests (`no InvenTree test stack; run make test-inventree`).
- Gate, contract lines: `test_contract_lines_carry_no_digest_and_json_keeps_it[en|uk]`,
  `test_a_contract_edit_does_not_change_its_human_line` (edited copy: same human line, different
  full `--json` digest) and `test_cli_golden_paths` with the refreshed fixture.
- Gate, InvenTree prefix: `test_inventree_lines_show_a_prefix_and_json_keeps_the_digest` for
  probe, capture and upgrade under `KN_LOCALE=en` and `uk`: the line equals its golden, holds no
  64-hex value, its `Digest` is exactly the first 12 characters, and `--json` gives the full digest.
  `test_the_target_against_itself_is_compatible_and_the_suite_passes` checks the stored upgrade
  report keeps the full digest.
- Gate, typed-back input: `test_a_displayed_prefix_is_refused_as_profile_input` gives exit 1,
  `E_CONTRACT`, path `$/schema_digest`. `test_display_digest_refuses_a_non_digest` covers prefix,
  uppercase, overlong, empty, `None` and non-hex input.
- Gate, catalogs: `make ci` prints `[catalogs] 0 finding(s)`.
- `make ci` before the review: exit 0, 2694 passed; spec-plan, research register, doc links and
  Markdown checks 0 findings. Final `make ci` on the closed tree: see Handoff.

## Task review

Reviewed the working tree on base `090f003d8f6c8cee54066cc88488f81b80818be3` in a fresh
general-purpose subagent (model not reported; same family as the author). Verdict: `pass`. The
reviewer ran mutation probes on a temporary copy (full digest through `_shown`, unabbreviated capture
and upgrade lines, digest back in the contract line, length 16, no validation, truncated contract
JSON digest, relaxed profile pattern); each failed at least one test.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | Weak test: truncating `digest` in `upgrade_report.py:70` to 12 characters failed no test, because the new upgrade case feeds a hand-made result | Fixed: `test_the_target_against_itself_is_compatible_and_the_suite_passes` asserts the full report digest; the same mutant now fails it |
| R-2 | minor | Weak test: the `uk` runs repeat the `en` runs, since nothing reads `KN_LOCALE` and the Ukrainian catalog holds no `cli.*` messages | Accepted with explanation: the runs show operator lines are English whatever the host locale, which is the localization promise; a comment at `LOCALES` now states this |

## Handoff

No remaining work in this task. `package-identity-display` owns the SATCOM and book lines.

Plan: `digest-display-policy` removed; `package-identity-display` added to `compact-keys` and to the
`Requires` of `compact-keys-implementation-audit` in its place. Before: 163 tasks (141 agent, 22
human; BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15). After: 163 tasks (141 agent,
22 human; same statuses). Priority agent task: `package-identity-display`.

Final `make ci` on the closed tree, after the review fixes and plan edits: exit 0, 2694 passed;
catalogs, fixture check, Markdown, doc links, spec-plan and research register 0 findings.
