# Observation bindings

## Work contract

Plan task `exchange-observation-bindings` as it stood when work started:

```markdown
#### exchange-observation-bindings

An offer has several price breaks, and a part has several parameters. The exchange ledger must bind
each of them, and a receipt must know how exactly the counterpart stores a number.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: Findings IAP-1 and IAP-2 of
  [record 0105](0105-inventree-exchange-inventree-adapter-profiles.md), finding DIA-17 of
  the [data interchange audit](0094-data-interchange-data-interchange-implementation-audit.md),
  the [exchange journal](../current/data-interchange.md#exchange-journal), and the
  [adapter profile](../current/inventree-exchange.md#adapter-profile). No adapter has written a
  journal yet, so its format can still change.
- User-visible outcome: Each price break of one offer and each parameter of one object has its own
  binding, sync state and receipts. A parameter template, which stands for an attribute-dictionary
  field and has no KN ID, can be bound. Today the second price break of an offer is refused as
  `duplicate_binding`, and a price that the counterpart rounds to its declared scale reads back as
  `read_back_differs`.
- Scope boundary: What identifies a bound observation or template beside the KN ID of its subject,
  in the ledger keys, contract, indexes and replay; and the counterpart scale in the write, the
  intent and the read-back. Objects still bind once to each resource. No adapter.
- Data and artifact paths: `src/kn/interchange/ledger/`, `src/kn/interchange/sync/`,
  `contracts/core/interchange/`, `tests/interchange/`, `tests/integration/test_exchange_ledger.py`,
  `tests/integration/test_exchange_sync.py`.
- Execution path: Add failing cases for two price breaks of one offer, two parameters of one part, a
  template, and a rounded price, then change the ledger.
- Acceptance gates: Two price breaks of one offer and two parameters of one part bind, replay to
  identical rows, and project once in a rebuild. A second binding of the same price break is
  refused. A price rounded to the declared scale reads back as `read_back_equal`, also after a
  recovered call, and a difference beyond that scale reads back as `read_back_differs`. `make ci`
  passes, and the exchange integration tests pass locally.
- Documentation target: [Data interchange](../current/data-interchange.md).
```

The dependency note that no adapter had written a journal is older than the read import. That
import writes object bindings. A binding line that omits `series` stays an object binding, and an
intent that omits `scale` has no declared scale.

## Implementation and decisions

- **Series, not a second KN ID.** `bindings.series` is required text. An object leaves it empty.
  An observation stores the SHA-256 of its canonical condition set
  (`observation_series`), which is the wire `series` when the keys cannot travel as conditions,
  or the interchange field id when the observation has no conditions. A second binding of the
  same subject, counterpart, resource and series is `duplicate_binding`, including a different
  counterpart key.
- **Templates use an empty KN ID.** PostgreSQL treats nulls in a unique index as distinct, and
  the contract index cannot say otherwise. A template stores `kn_id` as `""` and its series is
  the attribute-dictionary field, such as `param.operating_temp_min_max`. A template cannot
  redirect. The binding id is unchanged: counterpart, resource, counterpart key and version.
- **Import still binds objects.** `LedgerView.by_object` indexes only an empty series, so an
  observation is not a second object. The read import does not write observation bindings.
- **Scale lives on the intent.** `Write.scale` is copied onto the intent before the call. Read-back
  passes that scale to the existing echo rule. The receipt keeps the text it read and gains no
  column. A missing scale, a negative scale, or a boolean is refused before the intent is
  appended. Recovery reads and does not send again, and it uses the stored scale. At scale 6,
  writing `0.0012345678` and reading `0.001235` is `read_back_equal`. Reading `0.001234` is
  `read_back_differs`.
- **Contract.** `render()` is the ledger source. The contract stays `kn.core.interchange` `1.0.0`
  and now has 142 fields. `bindings_active_subject_idx` is
  `(kn_id, counterpart_id, resource, series)`. The CLI golden records the new digest.

## Acceptance evidence

Status: accepted.

- `uv run pytest tests/interchange tests/identity/test_lineage_receipts.py -m "not integration and
  not heavy"`: passed. Two price breaks, two parameters and two templates bind. The same break and
  the same template are refused. An object still binds once. A line without `series` loads as an
  object. A rounded price is `read_back_equal` after a crash and a recovery, and a difference
  beyond the scale is `read_back_differs`, also with no declared scale.
- `source scripts/shared/common.sh && kn_load_env && kn_with_test_database uv run pytest
  tests/integration/test_exchange_ledger.py tests/integration/test_exchange_sync.py`: 4 passed.
  A second series inserts and the same series is refused by `bindings_active_subject_idx`. A
  rebuild projects the six observation and template bindings once, and a second rebuild matches.
- `make ci`: passed. 2456 lightweight tests passed, and the checks before them passed.

## Handoff

The plan went from 137 tasks (115 agent, 22 human) to 136 (114 agent, 22 human). Agent tasks with
human prerequisites stayed 79. Statuses went from BLOCKED BY HUMAN=9, CLEAR=101, HUMAN-GATED=13,
RUN NEEDED=14 to BLOCKED BY HUMAN=9, CLEAR=100, HUMAN-GATED=13, RUN NEEDED=14. Stages went from
DELIVERY=130, MODEL=7 to DELIVERY=129, MODEL=7. `inventree-write-export` has no open prerequisite.
The next agent task is `inventree-write-export`. `data-interchange` stays `shipped`.
`inventree-exchange` stays planned. IAP-1, IAP-2 and DIA-17 are closed. No commit or push was made.
