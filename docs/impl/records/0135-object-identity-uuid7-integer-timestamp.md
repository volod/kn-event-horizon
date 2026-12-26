# UUIDv7 integer timestamp

## Work contract

```markdown
#### uuid7-integer-timestamp

A minted KN ID can carry the wrong millisecond, and a pre-1970 instant mints an ID instead of being
refused.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: [Record 0124](records/0124-adhoc-compact-key-study.md) finding F-9. Observed:
  `new_id` in `src/kn/identity/journal.py` computes `int(occurred_at.timestamp() * 1000)`, which
  gives 1000 for `1970-01-01T00:00:01.001Z` and 0 for `1969-12-31T23:59:59.999999Z`. Impact: the
  timestamp in new KN IDs can be off by one millisecond, and pre-epoch instants are accepted.
- User-visible outcome: New KN IDs carry the exact millisecond of their instant, and a pre-1970
  instant is refused. Every minted ID keeps its value.
- Scope boundary: UUIDv7 timestamp arithmetic and range checks. Existing IDs and the journal format
  are unchanged.
- Data and artifact paths: `src/kn/identity/`, `tests/identity/`.
- Execution path: Add failing regressions for the two instants above, then compute milliseconds
  with integer arithmetic on a UTC `timedelta`.
- Acceptance gates: `1970-01-01T00:00:01.001Z` gives 1001, the pre-1970 instant is refused, IDs
  minted in one millisecond are distinct, and replaying the existing identity journal gives the same
  KN IDs. No code orders events by UUIDv7 value. `make ci` passes.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 161 tasks, 139 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=124, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=151, MODEL=10. Priority
agent task: `uuid7-integer-timestamp`. Work started from revision
`a0f1b1506f6c36c9cd28f0acfbda85d555d15207`. Dependency met: record 0124 is accepted and its finding
F-9 names this task. The task has no `Requires`.

- Order and time: The ID carries the floor of the instant's UTC milliseconds.
  `1970-01-01T00:00:01.001Z` gives 1001, `.001999` still gives 1001, the epoch gives 0, and an
  instant with another UTC offset gives the millisecond of the same UTC instant. IDs minted in one
  millisecond are distinct. An object minted later with an earlier instant keeps its place in the
  journal, because sequence and not the ID defines event order. Tests:
  `test_new_ids_carry_the_exact_millisecond`, `test_every_millisecond_is_exact`,
  `test_ids_minted_in_one_millisecond_are_distinct`,
  `test_journal_order_does_not_follow_the_id_timestamp`.
- Recovery: A journal whose ID carries the rounded millisecond of the old arithmetic replays to the
  same ID and file bytes, and a retried mint returns that ID. A refused mint writes no identity
  event and no review decision, and the journal accepts the next write. Tests:
  `test_ids_minted_with_the_old_arithmetic_replay_unchanged`,
  `test_refused_mint_leaves_the_journal_unchanged`,
  `test_refused_match_mint_leaves_the_journal_unchanged`,
  `test_refused_reclassification_writes_no_review_decision`.
- Bad input: `1969-12-31T23:59:59.999999Z`, and a 1970 local time that is before the epoch in UTC,
  are refused with `ValueError`. A datetime without a UTC offset is refused instead of being read
  as local time. Tests: `test_instants_before_the_epoch_are_refused`,
  `test_instants_without_an_offset_are_refused`. The upper bound cannot be reached: the last
  `datetime` is below 2**48 milliseconds, which `test_new_ids_carry_the_exact_millisecond` covers.
- Scale: Not applicable: the arithmetic is constant work per minted ID and reads no history.

## Implementation and decisions

`new_id` in `src/kn/identity/journal.py` computes `(utc(occurred_at) - UUID_EPOCH) // UUID_TICK`, a
floor division of two `timedelta` values, which Python does with integers. An instant before 1970
gives a negative number, so the existing range check refuses it. The bit layout, the random part and
the journal format are unchanged.

- `utc` also refuses a datetime without an offset. The old code read one as local time.
- The upper range check stays although the last `datetime` is below 2**48 milliseconds. It costs
  nothing and states the field width.
- Replay does not compare an ID with its event's millisecond, so IDs from the old arithmetic stay
  valid.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: `utc` in `src/kn/review/model.py` lets `OverflowError` escape for an instant whose UTC value is outside the calendar. `kn identity retire ... --performed-at 0001-01-01T00:00:00+01:00` ends in a traceback; a timestamp `KeyPart` and the export watermark raise the same error, and `instant_problems` reports nothing. Affects `evidence-model`, `object-identity` and `data-interchange` | Forward task `out-of-range-instants` in `compact-keys` |
| D-2: `docs/impl/records/README.md` ended at 0127 and named `0128` as unused while records 0128 to 0134 existed, and no check noticed. Affects `documentation-integrity` | The seven rows and the next sequence are added here, because this record needs its own row. Forward task `record-index-check` in `compact-keys` for the check |

## Acceptance evidence

Status: accepted.

- Failing first: on the base code 11 of the 21 cases in `tests/identity/test_minting.py` failed: four
  exact-millisecond cases, the sweep from the epoch, two pre-1970 cases, the missing offset and the
  three refused mints.
- Gate, exact millisecond: `1970-01-01T00:00:01.001Z` gives 1001 in
  `test_new_ids_carry_the_exact_millisecond`.
- Gate, pre-1970 refused: `test_instants_before_the_epoch_are_refused`, and the three
  `test_refused_*` cases show that no event or decision is written.
- Gate, distinct IDs: `test_ids_minted_in_one_millisecond_are_distinct` covers 1,000 IDs of one
  millisecond and each of the 74 random bits.
- Gate, unchanged replay: `test_ids_minted_with_the_old_arithmetic_replay_unchanged`, and a read-only
  replay of all 444 non-empty identity journals under `$DATA_DIR` with the base and the new code.
  Both gave the same objects and rows for 329 journals and the same refusal for 115, which use older
  formats or are damaged test inputs. 45 of the 778 IDs minted in the 329 journals differ from their
  event's millisecond and keep their value. The deployment journal
  `$DATA_DIR/identity/events-v1.jsonl` is empty, so the evidence comes from run and test journals.
- Gate, no ordering by UUIDv7: a search of `src/` for sorts, minima, maxima, `ORDER BY` and window
  orders finds event reads by `sequence` only. KN IDs sort candidate, successor and export lists for
  stable output; `can_link` refuses candidates of equal probability, so the ID never picks a winner.
  `test_journal_order_does_not_follow_the_id_timestamp` covers the journal.
- `make ci`: exit 0, 2858 passed, before the review; again after the plan and record update (see the
  handoff).
- Not run: `make ci-local` and `make test-integration`. The task gate names `make ci`, and the change
  touches no SQL path or service.

## Task review

Reviewed the working tree on base `a0f1b1506f6c36c9cd28f0acfbda85d555d15207` in a fresh
general-purpose subagent (Claude Opus 5.6, the author's model). Verdict: `pass`, no findings. The
reviewer compared 200,000 random instants (no wrong millisecond; 1,942 with the base code), replayed
the journals under `$DATA_DIR` with both versions, ran `tests/identity`, `tests/interchange`,
`tests/review` and `tests/engine` without integration and heavy tests, and ran `test_minting.py`
against six broken versions of `new_id`, each of which failed a test.

- The reviewer printed this record with the diff before writing the verdict, which the guide does not
  allow. It then held only the work contract and the failure cases.
- The reviewer reported 666 non-empty journals. A recount gives 444; the 115 refusals match.
- The reviewer noted D-1 for a direct `new_id` call, as an observation and not a finding.

## Handoff

No remaining work in this task. D-1 and D-2 are owned by `out-of-range-instants` and
`record-index-check`.

Plan: `uuid7-integer-timestamp` removed from `compact-keys` and from the `Requires` of
`compact-key-adoption` and `compact-keys-implementation-audit`. The two new tasks precede
`compact-key-contract`, and the audit requires both. Before: 161 tasks (139 agent, 22 human; BLOCKED
BY HUMAN=9, CLEAR=124, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=151, MODEL=10). After: 162 tasks (140
agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152,
MODEL=10). Priority agent task: `identity-reference-check-scale`. Capability `object-identity` keeps
its registry status.
