# Foreign identity attributes

## Work contract

```markdown
#### foreign-identity-attributes

A part that came from another producer never matches a local record of the same part, so the instance
holds it twice.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0163](records/0163-data-interchange-foreign-object-references.md),
  discovered work D-2. Observed: after an import from another producer, the identity attribute
  `part.manufacturer` holds the KN ID of that producer. A local record with the local manufacturer and
  the same part number resolves to `mint`. The next export states the foreign ID as the attribute and
  the local ID as the field.
- User-visible outcome: A part of another producer and a local record of it get one KN ID, and an export
  states only KN IDs of its own instance.
- Scope boundary: Identity attributes that hold a KN ID in package import from another producer. The
  match profiles, their thresholds and the contract do not change.
- Data and artifact paths: `src/kn/interchange/`, `src/kn/engine/`, `tests/interchange/`,
  `tests/integration/test_foreign_references.py`.
- Execution path: Add a failing match in each order of arrival, and a failing export. Then resolve the
  named object before the identity that its ID describes, and refuse a cycle of such objects.
- Acceptance gates: The part gets one KN ID in each order of arrival, and the export names the local
  manufacturer. A repeated import adds nothing after a merge of the manufacturer, and a rebuild gives
  the same objects and claims. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Work started
from revision `d7b5242`.

- Order and time:
  - The part of the other producer arrives first, and then a local record of it. The local record finds
    that part.
  - The local record arrives first, and its manufacturer is known here from an earlier package or
    from a local source. The part of the package finds that part.
  - The class files put a part before the organization that it names. The part names the local
    organization, also when that organization is new in the same package.
  - The manufacturer is merged here before a repeated import. The repeat adds nothing. A part that
    arrives after the merge names the survivor.
  - The producer changes another attribute of the part after the merge. That is no change of the
    manufacturer, so the import needs no review. Found during implementation.
- Recovery:
  - A rebuild gives the same objects, attributes and claims, also after the merge.
  - A journal from before this change holds the ID of the producer. A repeated import and a rebuild
    still accept it and keep its attribute.
  - The journal ends inside an identity of the package, after its match and before the object. A repeated
    import completes it. Found during implementation.
  - The instance was renamed, so a replay reads its own package as one of another producer. Its
    attributes still name the objects of this instance. Found during implementation.
- Bad input:
  - An attribute names an object that neither the package nor this instance has. The package is refused
    before the archive and the journal are written, and the diagnostic does not repeat the ID.
  - The attributes of two listed objects name each other, or one names itself. Refused in the same way.
  - The package lists the named object without a stated field, also at the end of a chain such as offer,
    variant, part and manufacturer. Each one gets its identity.
  - The identity of one object of the package needs a review. No identity of the package is journaled,
    also when that object names another new one.
- Scale: A long chain of names does not exhaust the stack. The order takes one visit for each name.

## Implementation and decisions

- **Resolution.** An identity reading keeps the source record of the object that it names.
  `src/kn/engine/identities.py` orders the identities of a load so that a named object comes first, and
  then replaces the value with the local object. No match profile or threshold changed.
- **Request digest.** It keeps the ID that the producer stated, as the version digest of a claim does.
  With the local ID, a repeated import after a merge would record a new decision.
- **Position.** A repeated or replayed decision names the object as of its place in the journal.
- **Check before the first write.** `_prepare` in `src/kn/engine/loader.py` resolves the whole load
  before it journals an identity. An object that is new in the load has no KN ID there, so a
  placeholder that no stored attribute can hold stands for it.
- **Unknown names are refused.** The attribute belongs to the blocking key of its class. Without it the
  part has no complete key, and with the foreign ID an export would state an ID of another instance.
- **Earlier journals.** A decision that recorded the producer's ID is repeated as it was. It keeps the
  foreign ID, because a journal is never rewritten. No enabled source has such a journal.
- **Merged names.** The matcher now reads the KN ID of a merged object as its survivor. This is
  outside the listed paths, in `src/kn/identity/matching/`, and it holds for every source. Without
  it this change would have caused a defect: after a merge of the manufacturer, any other changed
  attribute of the part would have needed a review.
- **Fixtures.** Packages in `tests/integration/test_package_subjects.py` now list the supplier that their
  offer names. Such incomplete packages are refused.
- The database cases are in the new `tests/integration/test_foreign_identities.py`, because they would
  take `test_foreign_references.py` far above the size aim.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `_prepare` in `loader.py` | The supplied profiles are uncalibrated, so a package part that matches a local one needs a review. The import is refused, and no command records a decision. Before this task the same import made a duplicate. Until `refused-load-rebuild` is done, the refused package also stops each rebuild | New task `package-identity-decisions`: with the supplied profiles, an accepted match gives one KN ID and a rejected one a new KN ID |
| D-2, `data-interchange`, `identity_observation` | Two producers state one LEI. A probe imported both: the second is refused with `the package identity needs review`, because the issuer is the producer. Older than this task | New task `shared-identifier-issuers`: one KN ID in each order of arrival |
| D-3, `data-interchange`, `_prepare` in `loader.py` | One package holds two parts with one manufacturer and one part number. A probe stops with `ValueError: link the record or its parent record before tracking its changes`, after the archive write and with a review in the journal. The rule from before this task gives the same | Task `refused-load-rebuild` updated: such a package is refused with an `InterchangeError` and leaves nothing behind |
| D-4, `data-interchange`, `with_objects` in `references.py` | An own package has a field that names an unlisted object of this instance. After a change of `KN_INSTANCE_ID` a probe of the rebuild stops with `name an object of this package or of an earlier import`. Older than this task | Task `import-producer-in-rebuild` updated: such a package rebuilds to the same claims |
| D-5, `object-identity`, `matching/registry.py` | A manufacturer is merged. A record that names the survivor did not find a part that names the merged ID: a probe gave `mint`. With this task it would also have refused a later change of the part | Fixed. `test_a_part_is_found_through_a_manufacturer_that_was_merged` failed and passes, and so do the two new cases in `tests/identity/test_match_registry.py` |
| D-6, `data-interchange`, `with_named` in `identities.py` | An own package lists an offer whose attribute names an unlisted supplier of this instance. After a rename the rebuild stopped, in a draft of this change only | Fixed. `test_an_own_package_observes_an_object_that_another_source_brought` failed and passes |

## Acceptance evidence

Status: accepted.

Before the change all seven first database cases failed: six with a duplicate part or the ID of the
producer, and the one for an earlier journal because its hook did not exist yet.

| Gate | Evidence |
| --- | --- |
| The part gets one KN ID in each order of arrival | `test_a_local_record_finds_the_part_that_a_package_brought` and `test_a_package_part_finds_the_local_record`, the second with a manufacturer from an earlier package and from a local source. They use the supplied profiles marked as calibrated, because an uncalibrated profile links no scored match |
| The same with the supplied profiles | Not one KN ID without a person: `test_a_shipped_profile_leaves_the_same_part_to_a_review` gives a review with the right part as the only candidate, and no longer a duplicate. D-1 owns the decision |
| The export names the local manufacturer | The first two tests read the identity attribute from the export snapshot and the manufacturer from the claim |
| A repeated import adds nothing after a merge of the manufacturer | `test_a_merge_of_the_manufacturer_changes_no_earlier_identity` |
| A rebuild gives the same objects and claims | Every import case above, and an import from before this rule |
| Defects are noticed | 17 planted defects. 16 failed at least one test, and the last one after a case was added for it. They were planted before three functions were split for the complexity limit |
| `make ci` | Exit 0, 4213 unit tests passed |
| `make ci-task` | Exit 0, 1620 selected tests passed |
| Identity, import, matching and rebuild database tests that the selector can miss | 140 passed |
| Heavy tests of package import, reordering, identity resolution and write scale | 4 passed |

The first two runs of `make ci` failed on the complexity limit, for `named_first`, `_prepare` and
`refuse_unknown`. The functions were simplified and split, and the limit did not change.

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 165 before (agent 143, human 22; CLEAR 128) and 166 after
(agent 144, human 22; CLEAR 129). This task left the plan. `shared-identifier-issuers` and
`package-identity-decisions` joined the group and the `Requires` of
`compact-keys-implementation-audit`. `refused-load-rebuild` and `import-producer-in-rebuild` got more
evidence and a wider gate. Next agent task: `refused-load-rebuild`, which matters more now, because a
matching part is refused where it was a duplicate before. The capability `data-interchange` keeps its
status.
