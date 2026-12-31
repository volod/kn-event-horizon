# Identity attribute suppression

## Work contract

```markdown
#### identity-attribute-suppression

An interchange package publishes the names, part numbers and other identifiers of an object to an audience
that may not read their source, and also after their captures were withdrawn and purged.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Discovered in: [Record 0187](records/0187-data-contracts-compact-keys-implementation-audit.md), D-13
- Dependencies: The owner decided that an identity attribute and an identifier follow their
  evidence, as `kn lineage` does for attributes. Observed:
  - An import with owner-private captures gives 22 objects. An audience without a right to them
    still gets all 22 with their identity attributes and 18 identifiers. The same holds after a
    withdrawal, a purge and a rebuild. `assemble` in `src/kn/interchange/export/query.py` reads the
    identity events without their rights or withdrawal.
  - `wire` in `src/kn/interchange/inventree/export/bodies.py` fills the name, MPN and SKU of a new object
    from the same attributes. After the capture of an offer was withdrawn, a new plan still created its
    supplier part with the SKU.
  - The claims that a stored plan names cover field values and no attributes, so apply accepts a
    plan whose attribute evidence was withdrawn after it was made.
- User-visible outcome: A package and an InvenTree plan name an object only by what their audience
  may read and what is still available.
- Scope boundary: What leaves KN. The identity journal keeps its events, and matching inside KN
  still reads them.
- Data and artifact paths: `src/kn/interchange/export/`, `src/kn/interchange/inventree/export/`,
  `src/kn/identity/`, `tests/interchange/`, `tests/integration/test_withdrawn_export.py`.
- Execution path: Add the failing cases for a package and a plan: no right, one of two sources
  permitted, withdrawn, purged, each also after a rebuild, and a stored plan whose attribute
  evidence is withdrawn before apply. Then let one rule decide for attributes, identifiers and field
  values. An object without a complete key that the audience may read is left out and listed in the
  loss report, as an object without a complete key is today. A relation or an observation of it is a
  loss too.
- Acceptance gates: No package or plan holds a value of a source that its audience may not read, or
  of a withdrawn capture; a search of the package bytes proves it. An attribute that a second
  permitted source states stays. The loss report names each left-out object without a value. Apply
  refuses a stored plan before its first request when evidence of an attribute that it sends was
  withdrawn. Two rebuilds give the same package. The book-rights cases pass without their exception
  for identity attributes. `make ci`, `make ci-local` and `make test-inventree` pass.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

The tests are in `tests/integration/test_identity_rights.py`,
`tests/integration/test_inventree_identity_rights.py` and
`tests/interchange/test_identity_evidence.py`. Each value is searched in the bytes of the package.

- Order and time:
  - The audience has no right to the only source: the object is left out, and the loss report names it.
  - One of two sources is permitted: its attribute stays, also when the other one was journaled last.
  - The newest capture of a record is withdrawn. A value that an earlier kept capture repeats stays,
    and the value that a withdrawn correction replaced does not return.
  - A merged object and its survivor each follow the evidence of what they state.
- Recovery:
  - Withdrawn and purged captures, each also after two rebuilds, which give the same package.
  - A stored plan whose attribute evidence is withdrawn before apply sends no request.
  - Purged content is captured again beside changed content: the purged attribute stays out.
  - A person decided the match of a record: its attributes follow the capture of the reviewed match.
- Bad input:
  - An event that names no capture with a claim gives no attribute.
  - A counterpart echoes a name that KN wrote: the echo is no evidence for it.
  - A source profile with an identity attribute that is no mapped field is refused.
- Scale: One export reads the claims of the identity fields once, not once for each object.

## Implementation and decisions

Work started from revision `b679c18` with a clean checkout. No dependency was unmet.

- `kn.interchange.export.evidenced` holds the one rule. A value, an attribute and an identifier each
  cite a stored claim, and `permitted` asks for the right to its source. The second copy of that check
  in the InvenTree plan is gone.
- `identity_origins` finds the capture and the record behind each statement of the journal, and
  `identity_evidence` finds their claims in one pass. The snapshot leaves out what has no evidence. The
  audience then chooses among the other statements in `naming`, which packages and plans share.
- The rule asks for a claim of the same field, record and capture, not only for a stored capture. A
  capture alone would let a name back in that KN itself wrote to InvenTree, and one that was purged and
  then captured again.
- An identifier has no field. Any claim of its record in the capture stands for it. The journal
  registers it once, so the match of a later record by the same identifier supports it too.
- An object without a complete readable key is left out of a plan also when it is bound. A bound object
  is still referred to by its InvenTree key, which tells nothing about it.
- A plan names the claims behind the attributes of its objects in `claims`, so the existing check
  before the first request and before each object covers them. The plan format did not change.
- No storage contract changed, so the local development database was not rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/engine/mapping/rules.py` | A source profile can declare an identity attribute whose field it does not map, as `tests/sources/fixtures/config/http.yaml` did. Its values would match objects and never have a claim, so no package could name the object. No enabled profile does this. Root cause: admission checked the attribute only against the identity profile. | Fixed: admission refuses it. `tests/engine/test_mapping_admission.py` has the case. |
| D-2 `src/kn/identity/lineage.py` | `kn lineage --permit` withheld identity attributes and match features from a restricted audience, but showed every identifier value. Expected: one rule for both, as the owner decided for exports. Root cause: the view treated identifiers as public keys. | Fixed: identifiers are withheld and counted. `tests/identity/test_lineage.py::test_an_audience_sees_its_facts_and_no_identity_values_without_rights`. |
| D-3 `tests/integration/stated_source.py` | The fixture recorded identity events with an invented capture, and the fields of an object under another record. No test could see that an attribute had lost its evidence. | Fixed: an object record cites its own capture and states its attributes as fields. |
| D-4 `tests/integration/test_identity_effects.py` | `test_a_merge_reads_only_what_the_two_objects_touch` failed in one `make ci-task` with other index read counts. It then passed three times alone and once with its file. This task changes no merge code. Root cause: the plan choice follows the table statistics, as already recorded. | Linked: `merge-read-count-check` owns it and names this failure. Its acceptance check asks for ten passes in a row with and without `ANALYZE`. |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| No value of an unreadable source or a withdrawn capture | `test_identity_rights.py` and `test_inventree_identity_rights.py` search the package bytes. Their cases for rights, withdrawal, purge and merge failed on the revision before the change. |
| An attribute of a second permitted source stays | `test_an_attribute_that_a_permitted_source_states_stays`, with either source journaled last. |
| The loss report names each left-out object without a value | The same tests read the loss report, also for an observation and a relation. |
| Apply refuses the plan before its first request | `test_stored_plan.py::test_a_plan_is_not_applied_after_the_evidence_of_a_part_number_was_withdrawn`: the withdrawn number is in no field of the plan. |
| Two rebuilds give the same package | `_rebuilds_give` in each case. |
| Book rights without the exception | `test_package_rights.py` and `test_write_export.py` give each attribute the rights of its book. |
| `make ci` | Passed. |
| `make ci-local` | Passed: 5196 passed; 679 passed; 1 passed. An earlier run failed in `test_source_replay.py`, which expected one confirmation of a fixture that now maps two fields. |
| `make test-inventree` | Passed: 26 tests. |

`make ci-release` was not run. It belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 199 tasks, 175 agent and 24 human. After: 198 tasks, 174 agent and 24 human.
- `documented-limits-implementation-audit` no longer waits for this task.
