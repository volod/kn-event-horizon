# Package identity decisions

## Work contract

```markdown
#### package-identity-decisions

A package with a part that matches a local one is refused, and a person has no way to confirm the
match.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0167](records/0167-data-interchange-foreign-identity-attributes.md), discovered
  work D-1. Observed: a local part exists, and a package of another producer brings the same part. The
  supplied profiles are uncalibrated, so the match needs a review and the import is refused with
  `the package identity needs review`. The refusal records no review item, and `kn identity` has no
  command that links a source record to an object.
- User-visible outcome: A person confirms or rejects the match once, and the package then imports.
- Scope boundary: Identity reviews of package import. The match profiles, their thresholds and the
  package format do not change. No match is accepted without a person.
- Data and artifact paths: `src/kn/interchange/`, `src/kn/review/`, `tests/interchange/`,
  `tests/integration/test_foreign_identities.py`.
- Execution path: Add a failing import, decision and repeated import with the supplied profiles. Then
  offer the candidates of the refused package for a decision, as the InvenTree read import does,
  without leaving a package that stops a rebuild.
- Acceptance gates: With the supplied profiles, an accepted match gives the part one KN ID and a
  rejected one gives it a new KN ID. A repeated import adds nothing, and a rebuild gives the same
  objects and claims. Before the decision a rebuild succeeds. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 168 tasks, 146 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=131, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=158, MODEL=10. Work started
from revision `b7c97b2`. Record 0167 is accepted.

- Order and time:
  - A local part exists and a package brings the same part, with the supplied profiles. The import is
    refused and offers the match. Accepted, the part has one KN ID. Rejected, it has a new one.
  - The manufacturer and the part both need a review. The part is offered after the manufacturer is
    decided, because its attribute names that object.
  - The package is imported again before the decision. It is refused again and asks nothing new.
  - The candidate is merged before the decision. A repeated import offers the survivor. If it is retired,
    the package imports without a decision. The second case was found during implementation.
  - A newer package of the same part is refused before the first one is decided. Only the newest match
    can be decided. Then both packages import.
  - A person changes the decision after it took effect. The command is refused and names the commands
    that correct an identity, because the objects exist already.
- Recovery:
  - A rebuild succeeds before the decision, after it and after the import, with the same journal.
  - The decision is durable and its identity events are lost. `kn review replay` or a rebuild adds them.
  - An earlier importer archived the package before it refused it. After the decision a rebuild
    completes it.
  - The import command commits the review, although it reports a refusal.
- Bad input:
  - Two parts of one package match each other. The candidate does not exist here, so nothing is
    offered or recorded.
  - A match names an object that is new in the package. Nothing is recorded for it.
  - The identifiers of an object contradict each other. The conflict is offered, and a rejection
    creates no object: the package stays refused.
  - An InvenTree match is rejected. It gets no object, as before.
  - The database is unavailable. The import is refused and records nothing.
- Scale: A package with many matching parts offers all of them in one refusal, and one lookup tells
  whether a match is decided.

## Implementation and decisions

- **Refusal.** `_prepare` in `src/kn/engine/loader.py` now collects every match that needs a review.
  The new `src/kn/engine/identity_reviews.py` writes those that a person can decide to the identity
  journal, as the InvenTree import does. The package is still not archived. The importer raises after
  its transaction, so the reviews reach the database as well.
- **Record 0168 changes in one point.** A refused import left the journal unchanged. Now it adds its
  questions, and nothing else. Three test files that compared the journal expect exactly that.
- **Accepted match.** The existing effect of the queue links the record. A repeated import has the same
  request digest as its review, so the state notes which review a decision answered, and the loader uses
  the object without another match.
- **Rejected match.** The decision itself mints and links an object, because a package imports only
  as a whole. The alternative was to read the decision log during the import. It would have needed a
  second match for each request, and a rejection could have changed its meaning between two imports.
- **Rejected conflict.** It creates nothing. A conflict is about an object that this instance already
  knows, and a second object would hold a contradicting identifier.
- **Second thoughts.** An acceptance that took effect cannot become a rejection, or the reverse. The
  object can have claims by then, so the command refuses and names the `kn identity` commands.
- **Open question.** It is resolved again on each import. A later match of the same request replaces
  it in the state, so a rebuild finds the answer.
- **Outside the listed paths.** `src/kn/engine/`, `src/kn/identity/state.py`, `events.py` and
  `matching/ingest.py`, because the loader and the journal own these steps. The database cases are
  in the new `tests/integration/test_package_reviews.py`, because of the size aim.
- The match profiles, their thresholds and the package format did not change.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `_is_decidable` in `identity_reviews.py` | A match depends on an object that only the refused package has: two equal parts in one package, a new own object with the LEI of another object, or a known part with a new manufacturer. Tests in `test_refused_load.py`, `test_own_packages.py` and `test_package_reviews.py` show the refusal without a review item. Older than this task | New task `package-new-object-decisions`: each of the three can be accepted and rejected, and the package then imports |
| D-2, `inventree-exchange`, `Resolver` in `identify.py` | A probe rejected the name match of a company of the scripted instance. Two more imports ended `partial` with `identity_review` 1, `reference_unresolved` 4 and `subject_unresolved` 5. The object can never import. Older than this task | New task `inventree-rejected-matches`: the company gets a new KN ID and the next import is complete |
| D-3, `ingestion-engine`, `load_records` | A match that needs a review blocks the batch of an HTTP, curated or prefetched source, and no review item exists. Found by reading the code. The limit was only documented, without a task | New task `engine-identity-decisions`: a blocked batch loads after its decisions |
| D-4, `data-interchange`, `UnlinkedRecord` | An object is retired and restored, and its package is imported again. The refusal says `needs review`, but nothing can be decided, because the record has a match and no link. The `restored` case of `test_refused_load.py` shows it. Older than this task | Task `restored-object-replay` updated with this evidence. Its gate already requires that a live import after the restoration loads the record |

## Acceptance evidence

Status: accepted.

On the source of `b7c97b2` all 15 database cases that existed then fail with the plain refusal.

| Gate | Evidence |
| --- | --- |
| With the supplied profiles, an accepted match gives one KN ID and a rejected one a new KN ID | `test_a_decided_match_lets_the_package_import`, both outcomes |
| A repeated import adds nothing, and a rebuild gives the same objects and claims | The same test and every other import case of `test_package_reviews.py` repeat the package. They rebuild and compare claims and journal |
| Before the decision a rebuild succeeds | The same test rebuilds after the refusal, after the decision and after the import |
| The normal commands work | `test_the_commands_offer_decide_and_import` runs import, rebuild, `review list`, `review decide`, import and rebuild on a committed database |
| Defects are noticed | 14 planted defects. 12 failed a test at once. The other two failed after a case was added for each: an older package imported again, and the present name of a repeated question |
| `make ci` | Exit 0, 4238 unit tests passed |
| `make ci-task` | Exit 0, 1748 selected tests passed |
| Package, identity, review, exchange decision and InvenTree matching database tests | 210 passed |
| Heavy tests of package import, reordering, identity resolution, rebuild, interruption, replay scale and write scale | 7 passed |

The first complexity check failed for `_prepare` and `with_named`. Both were split, and the limit did
not change.

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 168 before (agent 146, human 22; CLEAR 131) and 170 after
(agent 148, human 22; CLEAR 133). This task left the plan. `package-new-object-decisions` joined the
group and the `Requires` of `compact-keys-implementation-audit`. `engine-identity-decisions` and
`inventree-rejected-matches` joined `source-acquisition` and the `Requires` of its audit.
`restored-object-replay` got more evidence. Next agent task: `reexport-merge-proof`. The capability
`data-interchange` keeps its status.
