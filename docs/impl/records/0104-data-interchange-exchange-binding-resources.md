# Exchange binding resources

## Work contract

```markdown
#### exchange-binding-resources

One KN object can be bound to several resources of one counterpart, and the exchange ledger must
keep those bindings and their field owners apart.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: Finding DIA-13 of the
  [data interchange audit](records/0094-data-interchange-data-interchange-implementation-audit.md),
  the [exchange ledger](current/data-interchange.md#exchange-ledger), and the InvenTree
  [resource mapping](../design/integrations/inventree.md#resource-mapping).
- User-visible outcome: Bindings, field owners, sync rows, plan operations, conflicts and receipts
  name the counterpart resource as well as the interchange class. A manufacturer part bound to an
  InvenTree `ManufacturerPart` and to an InvenTree `Part` keeps both bindings active, each with its
  own field owners. Today `bindings.resource` holds the interchange class, the counterpart resource
  is only text inside the key, and the second binding is refused as `duplicate_binding`.
- Scope boundary: The `kn.core.interchange` ledger contract and its registry copy, natural keys,
  the active binding indexes, the journal codec, replay checks, the representative fixture and the
  sync session. The wire contract `kn.interchange` does not change. No adapter.
- Data and artifact paths: `contracts/core/interchange/`, `src/kn/contracts/resources/interchange/`,
  `src/kn/interchange/ledger/`, `src/kn/interchange/sync/`, `tests/interchange/`,
  `tests/integration/test_exchange_ledger.py`, `tests/integration/test_exchange_sync.py`.
- Execution path: Write the failing two-resource fixture first, then change the contract, replay and
  the session.
- Acceptance gates: One KN ID binds to two resources of one counterpart, and a second active binding
  for the same resource and KN ID is still refused. Field ownership is per counterpart resource and
  field, and one field of one resource still has one owner. The journal replays to identical rows,
  and a rebuild projects them once. `make ci` passes, and the exchange integration tests pass
  locally.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Implementation and decisions

- **Two names per row.** `resource` is now the counterpart's own resource name, and the new
  `class_id` is the interchange class. Bindings, field owners, sync rows, plan operations,
  conflicts, receipts and journal claims carry both
  ([exchange ledger](../current/data-interchange.md#exchange-ledger)). The stored `field_sync` and
  `plan_operations` tables get both through `binding_id`, as before. The contract goes from 137 to
  141 fields and keeps the development version `1.0.0`.
- **Keys.** The natural keys, the two active binding indexes and the field owner key have the same
  columns as before, and `resource` in them now means the counterpart resource. `class_id` is in no
  key. A counterpart object is bound to one KN object whatever its class, and the wire contract
  puts each field on one class, so the class adds nothing to a key.
- **Class agreement.** The class used to be part of the binding key, so a row could not cite a
  binding of another class. Replay now checks this directly, and a session checks the field owner's
  class.
- **Resource names.** A resource matches the existing ledger token pattern. A class ID has a dot,
  so a caller that swaps the two values is refused. Names follow the adapter profile
  (`manufacturer_part`), not the model name (`ManufacturerPart`).
- **Checks before the append.** `bind` and `own` check the resource, class and field first. A bad
  row in an append-only file would block every later replay.
- **Journal format.** The file name stays `ledger-v1.jsonl`. A line without `class_id` is refused,
  not converted, because the old key held the counterpart resource only as free text. No adapter
  has written a journal, and the project's data directory has none.
- **Merge.** A merge still takes one pair of bindings of one resource. Two objects that are both
  bound to two resources need two merges.
- **Specification.** [Data interchange](../../design/spec.md#data-interchange) now says that
  ownership is declared per counterpart resource and that one KN object can be bound to several
  resources. This is the rule the task's gates set.

Two defects in the same code were found during the work and fixed, each with a regression test:

| Defect | Effect before the fix |
| --- | --- |
| The plan version left out the counterpart object key | The same change written to two objects shared one plan. Its approval covered only the last one, so replay and rebuild refused the journal with `bind the approval to the plan` |
| `bind` and `own` checked and appended under separate locks | Two sessions could both store an active binding for one KN ID, or two owners of one field. Replay then refused the bindings and silently kept the later owner |

## Acceptance evidence

Status: accepted on 2026-12-17. Reports are in `$DATA_DIR/exchange-binding-resources/acceptance/`.

| Gate | Command | Result |
| --- | --- | --- |
| Failing fixture first | A probe on the starting tree (`69cff9a`), then the new tests before the change | The second resource is refused as `duplicate_binding`, and the same change on two objects does not replay (`red-head.txt`). The new tests fail (`red.xml`) |
| One KN ID binds to two resources, and once to each | `test_one_object_binds_to_two_resources_and_once_to_each`; `test_database_refuses_a_second_active_binding_and_a_changed_replay` | Passed in the session, in replay and in PostgreSQL |
| One owner per counterpart resource and field | `test_each_resource_has_its_own_owner_of_one_field`; the same database test for the primary key | Passed |
| The journal replays to identical rows, and a rebuild projects them once | `test_one_change_is_written_to_each_resource_and_replays`; `test_rebuild_replays_both_resources_of_one_object_once` | Passed; a second rebuild gives equal rows in all eight tables |
| Exchange integration tests | `pytest tests/integration/test_exchange_ledger.py tests/integration/test_exchange_sync.py` | `3 passed` (`integration.xml`) |
| Each new guard has a test | The new tests on copies with one guard removed | Each copy fails: the shared lock, the owner class, the binding class and the plan key (`mutations.txt`) |
| Database integration tests | `make ci-dev` | `253 passed, 1 failed` (`ci-dev.txt`). The failure was in the new rebuild test, which dropped the schema before it drained the deferred foreign keys. Only that test changed, and it passes in the exchange run above. The full integration run was not repeated |
| Required gate on the final tree | `make ci`, `make lint-md` | `2282 passed`; format, lint, typing, complexity, shell lint, contract, fixture, link and plan checks clean (`ci.txt`) |

`tests/interchange/test_binding_resources.py` holds the new unit tests, and the concurrent cases
are in `tests/interchange/test_sync_concurrency.py`.

## Handoff

- Plan before: 140 tasks (118 agent, 22 human). After: 139 tasks (117 agent, 22 human).
- Removed `exchange-binding-resources` from the `Requires` of `inventree-adapter-profiles`, which is
  the next agent task. Its `Dependencies` now link the exchange ledger and state that the profile
  declares default owners per counterpart resource.
- Finding DIA-13 of the
  [data interchange audit](0094-data-interchange-data-interchange-implementation-audit.md) is
  closed, and its known limit is removed from the current-state page.
- `data-interchange` stays `shipped` and `inventree-exchange` stays `planned`.
