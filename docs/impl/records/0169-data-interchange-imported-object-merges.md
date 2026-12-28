# Imported object merges

## Work contract

```markdown
#### imported-object-merges

A package that merges two objects which are distinct in the receiving instance can never be imported.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0166](records/0166-data-interchange-unknown-package-subject.md), discovered
  work D-7. Observed: the import needs an authoritative identifier that both objects hold, but the
  registry refuses one identifier for two objects. A producer that merged two organizations exports
  both with the shared identifier. The import into an instance with both stops with
  `the package identity needs review`, and without stated fields with
  `a merge needs a shared authoritative identifier`. A package of the same producer into an empty
  instance fails too.
- User-visible outcome: An instance that receives a merge of a producer has one object with the
  claims of both.
- Scope boundary: The lifecycle state `merged` in package import, for every producer. Split import
  stays refused. A merge without a shared identifier in the package stays refused.
- Data and artifact paths: `src/kn/interchange/import_identity.py`,
  `src/kn/interchange/import_load.py`, `src/kn/identity/transitions.py`, `tests/interchange/`,
  `tests/integration/`.
- Execution path: Add failing imports of an exported merge into an empty instance and into one with
  both objects, for both kinds of producer. Then take the proof from the package, and load the
  shared identifier once.
- Acceptance gates: Each import gives one active object with the claims of both, and the KN IDs of
  the same producer stay. A repeated import adds nothing, and a rebuild gives the same objects and
  claims. A survivor that the same package retires is merged first. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Opened at `b0959e2` with 165 tasks (143 agent, 22 human). Record 0166 D-7 is available and there are
no open prerequisites.

- Order and time. Import an actual exported merge into an empty receiver and after both objects
  arrived separately, for the same and another producer. Check one active owner of both claims,
  preserved own IDs and one registration of the proof in `test_package_merges.py`. A retirement
  listed before its redirect must happen last.
- Recovery. Repeat each import and rebuild the database from the archive and journal. Compare
  objects, claims and journal. A merge with no field deliveries still needs identity evidence.
- Bad input. Refuse absent or non-authoritative package proof even with a local match. Check the
  journal stays unchanged. Keep split refusal and the existing cases of an already retired survivor
  and a single local owner.
- Scale. Check multiple redirects into one survivor. Index package records and keys once to avoid
  searching the package for every redirect.
- Additional cases. Check a common key on several sources, a redirect chain, cycles, expired and
  future keys, and an interrupted load or an earlier single-owner capture. The merge suites test
  each one.

## Implementation and decisions

- `import_read` indexes each object's authoritative keys at the manifest snapshot, checks both sides
  of each redirect and orders acyclic redirects with `named_first`. A foreign pair that already
  matches one object needs no lifecycle transition.
- `import_merges.for_matching` uses the original registration and link owners to keep requests
  stable after a transfer. It filters the observation used for matching only. The original ZIP
  remains the evidence. `import_load` resolves the participants even when fields are withheld.
- `finish_lifecycle` appends each merge after claims and before retirements. The journal records the
  opposite observation in `Merge.authoritative`. Both import and transition validation use the
  registry index to find the current holder. A redirect that needs a key from another source waits
  for that transfer.
- The capture code now distinguishes the new proof checks. Replay first tries valid merges,
  including a capture whose load was interrupted. An earlier capture that passes only the older key
  equality check can restore claims without granting a merge. The contract version and claim keys
  stay the same.
- The regression fixture uses the production package builder on two organization snapshots and the
  file import entry point. The database checks compare persisted object IDs and states, immutable
  claim rows, and journal bytes. A separate probe through the receiver's snapshot reader found D-7.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, data-interchange, `_proof` | Record 0166 D-7. Two distinct owners cannot both register the key required for import. Even a valid export is refused instead of joining the claims. | Fixed. Seven of eight initial import cases failed. The export matrix and fieldless key tests now pass for both producers. |
| D-2, data-interchange, `finish_lifecycle` | The loop follows file order. A retirement before a redirect makes the target retired and the merge is silently skipped. The package must join the objects first. | Fixed. Both retirement cases failed with active sources. Both now pass with two redirects and a retired survivor. |
| D-3, data-interchange, `test_refused_load.py` | The old refusal fixture gives both records the same authoritative LEI. It now describes an accepted merge. Keep the archive and partial journal checks with a real conflict. | Fixed. A third holder now causes the review refusal. Both existing assertions on unchanged durable data and recovery after a partial journal pass. The accepted case has its own import tests. |
| D-4, data-interchange, `_shared` | The package check compares only namespace and native ID. A key expired on either side or valid only in the future can authorize a merge. Only a key current at the package snapshot should do so. | Fixed. Four cases initially raised no error. Both validity boundaries on both records now fail closed. Weak and mismatched keys and splits remain refused. |
| D-5, data-interchange, `_lifecycle` | Two redirects to each other with a common key pass the pairwise check. Neither is a terminal survivor, so file order can pick a wrong survivor or fail a transition. Refuse cycles. | Fixed. The cycle test failed before the change and now rejects the redirect graph before writes. |
| D-6, data-interchange, `for_matching` | Two redirects share the same key with a survivor. If the last source holds it, the first redirect sees no participating holder. Apply the transfer from the holder first. | Fixed. The three-object export failed with the missing-proof diagnostic. The transfer now wakes the waiting redirect and the repeated import and rebuild pass. |
| D-7, data-interchange, `export/query.py` | `_recorded` reads only identifier events. A merge carries the opposite observation inside its own event. When each participant has an identifier of its own, re-export can omit the shared key and make onward import impossible. | Tracked by `reexport-merge-proof`. A PostgreSQL probe through `read_snapshot`, `build_package` and `open_package` returned one different LEI per organization and the missing-proof error. Check full and delta exports for both holder directions and import them into a fresh receiver. |
| D-8, data-interchange, `plan_import` and `for_matching` | First complexity gate scored the new branches 17 and 16 against the limit of 15. Split the planning steps. | Fixed. Moved participant discovery into the identity traversal and separated lifecycle operations. The intermediate lifecycle score of 24 and a reused variable with incompatible types were also corrected. Complexity and typing pass. |
| D-9, data-interchange, `_lifecycle` | Rejecting all intermediate targets to stop cycles also prevents a valid chain of pairwise proofs. Acyclic redirects should resolve to the final object. | Fixed. `test_intermediate_survivor` failed on the middle target and passes through replay with both IDs resolving to the final one. |
| D-10, data-interchange, `open_package` on rebuild | The earlier package check ignored key intervals. An accepted foreign package whose records already matched one owner could now fail before replay, losing access to both claims. Preserve earlier accepted evidence without letting an expired key prove a new merge. | Fixed. The expired-key test failed during rebuild. The same ZIP is refused on fresh import and both earlier claims replay with identical journal bytes. |
| D-11, data-interchange, `open_capture` | Skipping all earlier merge instructions for compatibility also skips valid proof in a capture archived before its load. Rebuilding such a package should complete the proven merge. | Fixed. Rebuild skipped the earlier package and restored zero claims. It now verifies valid proof first and restores the two claims and redirect. |
| D-12, data-interchange, `derivations.json` | After adding the capture rule, `make ci` failed at `contract-check` with five import model hashes and four inventory entries. The new rule needs the same integrity role as the earlier ones. | Fixed. Registered the fifth integrity digest. The key derivation inventory and contract checks pass. |
| D-13, task record, acceptance command | The first `make ci-task` stopped on MD013. The 432-character test selector exceeded the code block line limit. | Fixed. Split the command into shell continuation lines. `make lint-md` passes. |

## Acceptance evidence

Status: accepted.

The following production entry points and failure paths were exercised with isolated fixtures. The
first sandboxed database invocation could not open Docker. The Make target ran with Docker access
and stopped its temporary service. The first direct uv check required access to its cache. Neither
failure changed the test selection or the acceptance criteria.

| Check | Evidence |
| --- | --- |
| Four combinations of producer and receiver history | `test_exported_merge` passed for own and foreign packages into empty and populated databases. Both names resolve to the active object. One registration remains. Same-producer IDs survive. |
| Repeat and recovery | The tests import the same ZIP twice, compare the journal byte for byte and check the database objects and claim rows after rebuilding. Both earlier-capture checks pass. |
| Retirement and proof | `test_merge_before_retirement_without_fields` and `test_new_shared_identifier_without_deliveries` pass under both producers. The first checks the proof on the opposite side and both prior owners. The split, invalid key and cycle checks pass. |
| Integration | 98 passed with the command below, including the original single owner, local retirement, and refusal and recovery cases. |

```bash
make test-integration TESTS="tests/integration/test_package_merges.py \
tests/integration/test_refused_load.py \
tests/integration/test_package_subjects.py \
tests/integration/test_import_validity.py \
tests/integration/test_emptied_observations.py \
tests/integration/test_foreign_references.py \
tests/integration/test_foreign_identities.py \
tests/integration/test_interchange_import.py \
tests/integration/test_identity_lifecycle.py --tb=short"
```

- `make ci` passed with 4227 unit tests, after fixing D-12.
- `make test-heavy TESTS=tests/integration/test_interchange_import.py` passed the supply round trip,
  including repeat import, delta and rebuild.
- `make ci-task` passed after D-13. All 4284 tests passed (4227 unit and 57 service tests).

No task gate requires `make ci-local`, `make ci-release` or `make test-inventree`. These were not
run. No heavy test changed.

## Task review

Not required, the group audit reviews it.

## Handoff

The forward plan had 165 tasks before and has 165 after (143 agent, 22 human, 128 CLEAR).
`imported-object-merges` left the plan and `reexport-merge-proof` joined it before the compact keys
audit. Its prerequisite list reflects both changes. No new human input or capability registry change
is needed. The affected capability is `data-interchange`. The next agent task is
`own-package-known-objects`.
