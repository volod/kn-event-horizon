# Object classes and classifications

## Work contract

Direct request of the project owner on 2026-12-28, after
[record 0181](0181-ingestion-engine-retired-record-loads.md):

1. Rebuild the local data.
2. An organization can have any number of roles, as a one-to-many relation, and the classification is
   extensible.
3. An object has several entity classes with a routing between them, and any number of classifications.
   A later record of a reclassified object then only adds an entity class or a classification.

The owner asked for 1 to be done, and for 2 and 3 as a change of the specification. This change covers
the local rebuild, the specification and the plan. It changes no code.

## Implementation and decisions

- The local database `kn` had only seeded content before the rebuild: vocabulary, the source catalogue
  and the installed contracts. The identity journal was empty, and no SATCOM row was loaded.
- The [object identity section](../../design/spec.md#object-identity) now has rules for entity
  classes, classifications, routing by class and reclassification. The earlier rule of one entity
  class and of a successor for a class change is replaced.
- The class of a record routes it, not the class of its object, because an object can have several.
- Classifications use the existing entity tags. They already are a one-to-many relation with evidence
  and validity, so a second table for roles would repeat them.
- A later record that states an ended class gives the object that class again, as the owner decided.
  So ending a wrong class lasts only until a source states it again, and the lasting correction is
  in the mapping of the source.
- Not stated by the owner, and chosen here: the ontology can declare two classes as disjoint, and only
  such a pair goes to review. Without it, one wrong identifier could make a part an organization. No
  class is disjoint until a reviewed row says so.
- A merge of two objects with different classes becomes possible, because the result can hold both.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/identity/` | The code gives an object one class, mints a successor for a class change and leaves out its later records. The specification now says otherwise. Root cause: the class is a column of the object. | Planned: `object-entity-classes`, with a gate that a record with an ended class loads without a review |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| Local rebuild | `make db-rebuild` passes, and each table has the same number of rows as before. The live `identity.matches` table accepts `left_out` |
| `make lint-md`, `make lint-spec-plan` | No finding |
| `make ci` | Passes, 4272 tests |

No code changed after the gates of record 0181, so no database or heavy test was repeated.

## Task review

Not required, the group audit reviews it.

## Handoff

Tasks before: 198, of which 174 for an agent and 24 for a person. After: 199, of which 175 for an agent
and 24 for a person. `object-entity-classes` is new and belongs to the group `identity-effects`, whose
audit requires it. `object-classifications` has a settled design. Both change a contract, so the local
data needs another rebuild after each.
