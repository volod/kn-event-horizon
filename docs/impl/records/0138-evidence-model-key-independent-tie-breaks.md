# Key-independent tie-breaks

## Work contract

```markdown
#### key-independent-tie-breaks

Some selections break ties by key value, so a change of key scheme would change which record wins.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: [Record 0124](records/0124-adhoc-compact-key-study.md) finding F-10. Observed:
  - `_correction_successor` in `src/kn/evidence/supersession.py` takes the minimum of
    `(recorded_at, key)`;
  - offer series in `src/kn/supply/series.py` and declarations in `src/kn/supply/declarations.py`
    order readings by `(observed_at, key)`;
  - `src/kn/evidence/candidates.py` ends candidate orders in the claim key while building tolerance
    groups;
  - `src/kn/identity/tracking/writer.py` finds a preceding claim by `ORDER BY claim_key LIMIT 1`;
  - `src/kn/identity/tracking/changes.py` orders versions by text, and
    `src/kn/identity/tracking/delivery.py` falls back to the fetch ID as the version.
- User-visible outcome: A winner, successor or current reading is chosen by a declared rule, a
  causal order, or an explicit conflict, and stays the same under any key scheme.
- Scope boundary: Every selection, ordering or tie-break that decides meaning from a key, in
  evidence, supply, review and identity code. Sorting by key for deterministic output stays.
- Data and artifact paths: `src/kn/`, `tests/`.
- Execution path: Add failing fixtures with tied timestamps and tolerance groups of values `0, 1, 2`
  at tolerance 1, and rerun them with every key replaced by a different random key. Then give each
  rule a declared tie-break, a causal order, or an explicit conflict.
- Acceptance gates: Every fixture gives the same winners, successors, readings, groups and conflicts
  under the original and the replaced keys, and the record keeps them as the key-independent
  baseline. A search for key comparisons in selection code finds only output ordering. `make ci`
  passes.
- Documentation target: [Evidence model](current/evidence-model.md) and
  [Part and supply model](current/part-supply-model.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 162 tasks, 140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10. Priority
agent task: `key-independent-tie-breaks`. Work started from revision
`472d4ec65c12c7635da3667407e1ce80cfee4311`. The task has no `Requires`; its dependency, record 0124
finding F-10, is accepted.

- Order and time: Claims, readings, declarations and record versions that share every compared time
  give the same winners, successors, readings, groups and conflicts when every key is replaced.
  - Values `0, 1, 2` at tolerance 1 form the same groups under `accumulate` and `priority`, also
    when a stronger claim states the middle value.
  - Equal claims, tied `fixed` holders, several empty claims and branched corrections name the same
    representative, criteria and conflict.
  - Two different supply readings, or two different declared origins, at one observed time are a
    conflict, and equal ones are not.
  - Two fetches of an unversioned record at one instant follow journal order, not fetch ID order.
- Recovery: A retried or rebuilt delivery that shares its instant with another one gives the same
  current version, change sets and claims. A rerun of a selection gives the same rows.
- Bad input: A record version that holds two claims for one field and item is refused by name before
  the journal changes, instead of one being picked.
- Scale: Not applicable: each tie-break reads only the claims, readings or versions that the
  selection already holds, and the claim lookup stays one indexed query.

## Implementation and decisions

The plan's first observation no longer holds: record 0123 replaced `_correction_successor`, and
`kn.evidence.supersession` already keeps every branch head. A test keeps that behavior. The other
observed code, and further uses found by the search, changed as follows.

| Code | Rule now |
| --- | --- |
| `kn.evidence.ties` (new), `kn.evidence.candidates.order` | Declared tie-break: value, source ID, newest observed time, the rest of the statement, journal position of the version, then the locator within it |
| `kn.evidence.modes` | Tied `fixed` holders keep that order, where the claim key ordered them |
| `kn.evidence.planning` | The strongest empty claim explains a cleared or held field, where the lowest claim key did |
| `kn.supply.series.label` | Readings at the newest observed time share a label when their content is equal, otherwise each is a `conflict` |
| `kn.supply.declarations.declared_origin` | Returns a `DeclaredOrigin` with the `country`, or the `conflicting` countries |
| `kn.identity.tracking.changes` | Version text only where the source declares an order, then journal position; a fetch ID or a package's version digest never orders |
| `kn.identity.tracking.claims`, `writer` | A slot of a record version has one stored claim; several are refused before the journal append |
| `kn.identity.calibration` | Samples follow journal or listing order, and imports follow capture times; newest imports with equal times are refused |
| `kn.review.selection` | Decisions recorded together give equal times, so the decision ID left the sort |

Decisions:

- The tie-break reads no recording time, because the specification promises that arrival order never
  decides a value. It reads no archive ID, because the
  [identifier design](../../design/identifiers.md) keeps archive IDs out of precedence.
- Neither the source's record key nor the locator orders claims of different versions, because the
  package import derives both from the producer's KN keys. `Context.positions` takes the journal
  position of each version from the identity state, and fact refresh passes it. It only decides
  which of several equal statements a fact cites. A selection without positions cites either one:
  value, criteria and validity are the same.
- Version text never orders under `fetch`: the engine uses that ordering only for sources without a
  version, and the package import names each version by a digest.
- Object values are equal in the tie-break, since only their KN IDs differ. Different objects still
  conflict, or are separate members.
- Supply rows give a conflict instead of a source or recording order: they carry no rank and no
  predecessor, so no declared rule prefers one.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Interchange export decides values by key. `_later` in `src/kn/interchange/export/observations.py` picks the greater `record_id` when two current statements share their change time: with record IDs `1...`/`2...` swapped between values `A` and `B`, `_current` returns `B` and then `A`. `_rows` in `src/kn/interchange/export/query.py` orders `identity.attributes` by event ID, and `_table_attributes` keeps the last row, so with swapped IDs it returns the newer and then the older reading. In the same module, readings of one field under several condition sets keep `fact_key` order, and `_object_fields` in `src/kn/interchange/inventree/export/choose.py` keeps the last one. Affects `data-interchange` and `inventree-exchange` | New task [`interchange-key-independent-order`](../plan.md#interchange-key-independent-order) in `compact-keys`, required by `compact-key-adoption` and the group audit |
| D-2: Archive replay orders captures of one instant by fetch ID: `iter_metadata` in `src/kn/archive/__init__.py`, `LedgerRow.order` and `kn.archive.ledger`. `_groups` in `src/kn/interchange/import_load.py` orders deliveries by `(fetched_at, version_text)`, and the version text can be a fetch ID. Journal position now decides between such versions, so on a first load this order can decide the current one. The identifier design asks for a declared capture order, and no task owned it. Affects `raw-archive` and `data-interchange` | Same task, `interchange-key-independent-order` |
| D-3: Supply rows carry no predecessor, so a curated correction with the same capture time as the row it corrects shows as a `conflict` until a later reading. No producer writes supply rows yet | Accepted and listed as a [known limitation](../current/part-supply-model.md#known-limitations). A conflict is explicit and never shows a wrong value as current, and canonical selection reads claims, which do carry predecessors. Reopen when a producer writes curated supply rows |
| D-4: A second value of a record with the same fetch time cannot be projected. Claims are recorded at their fetch time, and `write` refuses with "stored fact versions differ from the projection". Two tracked deliveries of one record with equal `fetched_at` and a refresh after each reproduce it at the start revision when the second fetch ID sorts last; when it sorts first, the new value was silently kept as history. Journal order now always takes the second value, so the refusal is certain. Affects `evidence-model` and `data-interchange` | New task [`same-instant-fact-projection`](../plan.md#same-instant-fact-projection) in `compact-keys`, required by the group audit |

## Acceptance evidence

Status: open.

### Key-independent baseline

Each scenario runs under the original keys and eight replaced key schemes. A scheme salts the digest
from which claim keys, record, version and event IDs derive, and gives each capture another archive
ID (`tests/key_schemes.py`). The expected outcomes are literal values in the tests, so
`compact-key-adoption` can rerun them against new keys. Sources: `M1`, `M2` and `M3` are ranked equal
makers, and `A1` and `A2` are lower-ranked aggregators.

| Scenario (`tests/evidence/test_key_independence.py`) | Outcome under every scheme |
| --- | --- |
| `accumulate`, tolerance 1, values 0 (M2), 1 (M1), 2 (M3) | Members 0 and 2; 1 corroborates 0; fact cites 0 |
| `priority`, tolerance 1, the same values | Conflict of 0, 1 and 2; winner criteria M2, runner-up M3 |
| `priority`, tolerance 1, values 0 (A2), 1 (M1), 2 (A1) | 1 wins by source rank, 0 corroborates, 2 is ignored; runner-up A1 |
| Equal support that differs in value, source, observed time or record | The lower value, the first source ID, the newer observation, the record journaled first |
| Equal support whose locators hold producer claim keys | The record journaled first |
| Two objects of one version under `accumulate` | Both are members; the fact cites the first locator |
| Equal support that differs in an evidence class no criterion ranks | `primary` before `secondary` |
| Equal support selected without journal positions | The claim with the earlier published time |
| Different objects from M1 and M2 in `priority`, `latest_observed` and `fixed` | Conflict; winner criteria M1, runner-up M2 |
| `fixed` with Beta (M1), Alpha (M2) and Gamma (A1) first seen together | `fixed_values_tie` of all three; Alpha shown, Beta runner-up |
| Two empty claims, from A1 and M1 | Cleared by M1 under `allow_clear`; otherwise held for review |
| Two corrections of one scheduled value at one time | `base` on day 15, `early` on day 30, `late` on day 50 |
| One source with two newest values | Conflict; without one of them the other wins by data time |
| 60 seeded random claim sets over modes, tolerances, reviews and empty claims | Equal to the outcome under the original keys |

| Scenario (`tests/supply/`, `tests/identity/test_key_independence.py`) | Outcome under every scheme |
| --- | --- |
| Prices 4.21 and 4.35 at the newest time, 5.00 before them | Both `conflict`, 5.00 `superseded`; a later 4.40 is `current` |
| Two equal prices at the newest time | Both `current`, then both `stale` |
| Origins MY and CN at the newest time | No country, conflicting CN and MY; MY twice gives MY; a later PH wins |
| Unversioned fetches at one instant with prices 1.10, 1.20, 1.10, 1.30 | Claims chain in that journal order; a rebuild and a retry give the same claims |
| Two fetches at one instant whose versions are named by a digest, in both orders | Claims chain in journal order |
| Versions `r1` and `r2` with one updated and one fetch time, in both arrival orders | `r2` is current, also after an unversioned capture |
| Set members and scalars of two fetches at one instant | One added, one changed, one unchanged and two removed |
| Calibration samples and imports | Last journaled version, last listed sample, import that started last; newest imports with equal capture times refused, older ones ignored |
| Two stored claims for one field of a version | Refused by name; the journal is unchanged |

### Checks

- `make ci`: exit 0, 3115 unit tests passed.
- Affected database tests (`make test-affected BASE=472d4ec65c12c7635da3667407e1ce80cfee4311`): 212
  passed with 2 workers in 650 s.
- Affected heavy tests, the second half of that target, with one worker: 18 passed in 404.47s (0:06:44).
- Failing first: against the source of the start revision, 23 of the 25 test functions fail under at
  least one scheme. Branched corrections and two newest values of one source already held. Four of
  the 23 fail there only on the missing `Context.positions` or `DeclaredOrigin`: the seeded random
  sets, the producer locator, the members of one version and the origins. Both added database tests
  fail before their change: the second claim is not refused, and refresh cites a claim by key.
- Search: `sorted`, `.sort`, `min`, `max`, `order_by`, `limit`, first and last element access and
  `next` in `src/kn/evidence`, `supply`, `review` and `identity`, filtered to lines that touch a key,
  an ID or a position. The remaining uses order output, order rows for locking or digests, or read a
  sequence already ordered by time, journal position or rank. `resolve.py` sorts match candidates by
  KN ID at equal score, and a score tie never links.
- `tests/e2e/fixtures/lineage-cli.json`: two cases changed. A conflict of two equal-rank prices now
  shows the lower price as winner criteria, so the version IDs that hash them changed, and so did the
  output order of the rows. Without the version and outcome IDs and the winner and runner-up criteria,
  the rows of both cases equal the earlier ones.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over
`472d4ec65c12c7635da3667407e1ce80cfee4311`. It read this record before its verdict and says so; its
findings come from the code and its own probes.

First verdict: fail.

| Finding | Severity | Outcome |
| --- | --- | --- |
| F1: The digest that names a package version ordered versions of one fetch time | major | Fixed. `test_a_version_named_by_a_digest_follows_journal_order` failed first. The projection refusal it exposed is D-4 |
| F2: Record keys and locators built from KN keys by the package import ordered equal claims | major | Fixed with journal positions. `test_refresh_cites_the_first_journaled_of_equal_claims` failed first |
| F3: The order of run IDs decided whether two older tied imports were refused | minor | Fixed. Only a tie of the newest imports is refused |
| F4: Claims that the tie-break called equal could differ in evidence class or object | minor | Evidence class now orders. Objects of one version with one locator and one original value stay interchangeable, documented in the evidence model; no producer writes them |

## Handoff
