# Reexport merge proof

## Work contract

```markdown
#### reexport-merge-proof

An instance that passes on an imported merge can lose the proof for its next reader.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0169](records/0169-data-interchange-imported-object-merges.md), D-7.
  Observed: import an own package with two organizations, each with its own LEI and the merged one
  also naming the survivor's LEI. A snapshot of the receiver exports one different LEI on each
  record. The next import stops with `a merge needs a shared authoritative identifier`.
  [Record 0172](records/0172-data-interchange-shared-identifier-issuers.md), D-4: the same refusal
  follows for a private identifier. An export states a private value as `source_qualified`, which proves
  no merge, when an object of another issuer holds it too.
- User-visible outcome: An instance can pass on a merge supported by the original authoritative evidence.
- Scope boundary: Identifier evidence on exported merges. A reviewed merge without shared
  authoritative evidence gains no invented identifier.
- Data and artifact paths: `src/kn/interchange/export/query.py`,
  `tests/interchange/test_package_export.py`, `tests/integration/test_package_merges.py`.
- Execution path: Reproduce the failure through `read_snapshot` and `build_package`. Include the
  observation carried by the merge event alongside the identifier recorded on the opposite
  participant. Check validity and redirected ownership.
- Acceptance gates: A full export and a delta after a merge share the proven identifier on both
  records. A fresh receiver imports that export and resolves both IDs to the survivor, including
  after rebuild. Check each side as original holder, a private proof with and without an object of
  another issuer that holds the same value, and keep unrelated keys intact. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 170 tasks, 148 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=133, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=160, MODEL=10. Work started
from revision `6dd18aa`. Records 0169 and 0172 are accepted, and no other task is required.

- Order and time:
  - Each side is the original holder of the shared identifier. The full export and a delta after the
    merge state it on both records, and a fresh receiver resolves both IDs to the survivor.
  - The survivor holds the identifier from an earlier merge. The export states it on the survivor too.
  - The survivor is merged later. The redirect then names the final object, which states the
    identifiers that proved both merges.
  - The reader made the first merge of a chain from an earlier package. The second merge is proven
    by the identifier that the first one moved. Found during implementation.
  - The reader has an older export, in which an object of another issuer states the private value as
    authoritative. The later merge joins nothing. Found during implementation.
  - The identifier expired after the merge. The export states its interval, and the import stays
    refused, because record 0169 requires a proof that is valid at the package snapshot.
- Recovery:
  - The receiver imports the export again and adds nothing. A rebuild gives the same objects, claims
    and journal.
  - The exporting instance reads its own export and keeps its objects.
- Bad input:
  - A reviewed merge names no identifier. The export invents none, and the import stays refused.
  - An object of another issuer holds the same private value. It stays a separate object, and the
    merge is still proven.
  - Two merges are proven by one private value of two issuers. The reader could not tell them apart,
    so the export states neither as a proof. The import is refused and joins nothing.
- Scale: The export reads the events once, and each merge looks up its own identifier. No case of its
  own.

## Implementation and decisions

- **Export.** The new `src/kn/interchange/export/identifiers.py` takes the identifier rules out of
  `query.py`, which was far above the size aim. It reads the identifier events and the merge events
  once. The object named in the merge event states the observation of that event. The other side and
  the final survivor state the identifier as the registry holds it now.
- **Final survivor.** An exported redirect names the last object of a chain, so that one needs the
  proof of each merge before it.
- **Private values.** The objects of a proven merge keep the value as authoritative beside an object
  of another issuer. The gate requires it. A value that proves merges into two survivors is
  `source_qualified` on all of them, because the reader would join both pairs.
- **Import, outside the listed paths.** `src/kn/interchange/import_merges.py` got two changes. A key
  that an earlier merge moved counts for the side that holds it (D-2). Two objects that are new here
  are not merged by a private value that a third object holds (D-3). Without the second change the
  new export would have turned a refusal into a wrong join.
- **Expiry.** An expired identifier stays no proof, as record 0169 decided. No current writer records
  an end, so only a journal event can cause it.
- **Tests.** The database cases are in the new `tests/integration/test_reexported_merges.py` and the
  unit cases in the new `tests/interchange/test_export_identifiers.py`, because both listed files
  are at or above the size aim. The first uses `read_snapshot` and `build_package`, and each
  receiver starts with an empty journal, archive and database.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `finish_lifecycle`, `lifecycle.submit` | A probe merged two named organizations by a package. The facts stayed one per object, and a rebuild gave one on the survivor. The next package with a name stopped with `ValueError: stored fact versions differ from the projection`. The same after a reviewed merge. Older than this task and independent of the export | New task `merged-object-facts`, first in the group, and required by `own-export-after-review`: after each identity change the facts equal those of a rebuild, and the later package imports |
| D-2, `data-interchange`, `for_matching` | A second merge, in a later package, is proven by the identifier that a first merge moved to one side. The import compared the object that first recorded it, and was refused with `the package identity needs review` | Fixed. `test_a_chain_of_merges_arrives[True]` failed before the change and passes |
| D-3, `data-interchange`, `for_matching` | An instance exports an object of issuer Q with a private value, later merges two objects by the same value of issuer P, and exports again. A reader of both exports joined all three objects without a message. Only possible with the export of this task | Fixed. Both cases of `test_a_proof_that_another_object_holds_from_an_earlier_export_joins_nothing` failed and pass. The package is refused and changes nothing |
| D-4, `data-interchange`, `export/identifiers.py` | One private value of two issuers proves two merges. The contract names no issuer, so the export proves neither and is refused as a whole | Task `identifier-issuer-exchange` updated: an export with both merges imports with both |
| D-5, `data-interchange`, `for_matching` | As D-3, but the reader imports a delta with the merge first and the older export last. The objects are joined. A full export in place of the delta is refused | Task `identifier-issuer-exchange` updated: a merge proven by a private value never joins an object of another issuer, whichever export arrives first |
| D-6, `data-interchange`, `export/select.py` | A probe exported, then imported a package with an earlier `as_of`. A delta since that export had no records, for a merge and for a new object and value. Revisions carry the time of the source | New task `delta-late-changes`: a full export and then each delta give the facts of a new full export |
| D-7, `data-interchange`, `test_package_reviews.py` | `test_the_commands_offer_decide_and_import` failed once in a wide run with `E_INPUT`. It did not start with the rebuild that the shared committed database needs, so it failed after another committing test in the same process | Fixed. It failed after `test_lineage_cli.py` in one process, and passes in that order with the rebuild |
| D-8, `data-interchange`, `for_matching` | `make complexity-gate` scored the change at 16 against the limit of 15 | Fixed. The holder check is a function of its own, and the gate passes |

## Acceptance evidence

Status: accepted.

Before the change all 18 first relay cases failed with
`a merge needs a shared authoritative identifier`. The two refusals that must stay already passed.

| Gate | Evidence |
| --- | --- |
| A full export and a delta share the proven identifier on both records | `test_the_next_instance_makes_the_same_merge`, 16 cases: full and delta, each side as the holder, and a public value, a private one, and a private one that another issuer also gave, before or after |
| A fresh receiver resolves both IDs to the survivor, also after a rebuild | The same cases and both chains import into an empty instance, repeat without a new claim or journal byte, and rebuild |
| A private proof with and without an object of another issuer | The same cases. The object of the other issuer stays separate where the package lists it |
| Unrelated keys stay intact | The same cases compare the keys of both records, and `test_export_identifiers.py` compares each authority and interval |
| Validity and redirected ownership | The expiry, renewal and chain cases of `test_export_identifiers.py`, and `test_a_chain_of_merges_arrives` |
| Defects are noticed | 10 planted defects, 7 in the export and 3 in the import. Each one failed a test |
| `make ci` | Exit 0, 4247 unit tests passed |
| `make ci-task` | Exit 0, 1051 selected tests passed |
| All database tests that name the interchange | 258 of 259 passed. The other one is D-7, which passes after its fix |
| Heavy tests of package import, reordering and the group history | 3 passed |

The exporting instance reads its own export after a rebuild in these tests. Without the rebuild it meets
D-1. Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names
them; the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 170 before (agent 148, human 22; CLEAR 133) and 171 after
(agent 149, human 22; CLEAR 134). This task left the plan. `merged-object-facts` and
`delta-late-changes` joined the group and the `Requires` of `compact-keys-implementation-audit`, and
`own-export-after-review` now requires the first. `identifier-issuer-exchange` got more evidence and
a wider gate. Next agent task: `merged-object-facts`. The capability `data-interchange` keeps its
status.
