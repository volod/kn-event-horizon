# Object Classifications

## Work contract

```markdown
#### object-classifications

An organization can hold only five supply roles, so KN cannot say that one legal entity is also a
publisher or a finance company.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0181](records/0181-ingestion-engine-retired-record-loads.md), D-1
- Dependencies: The owner asked for it. Observed: `organization.role` already holds several
  values for one object, but `kn.supply.objects.Role` and the interchange contract fix them to
  `manufacturer`, `brand_owner`, `distributor`, `authorized_reseller` and `contract_manufacturer`.
  `space.organization_role` has a list of its own. No production writer fills either table. Entity
  tags already give any object several concepts with evidence and validity.
- User-visible outcome: One object shows all that it is from every point of view, each with its source
  and validity, and a new kind of classification needs only vocabulary rows.
- Scope boundary: The [classification rule](../design/spec.md#object-identity): entity tags are the one
  relation from an object to any number of classifications, for all domains. One open role scheme
  replaces both fixed lists, and the two role tables are removed. Sources, curated files and the
  InvenTree import write the tags. The [entity classes](current/object-identity.md#entity-classes) are
  available.
- Data and artifact paths: `src/kn/supply/objects.py`, `src/kn/semantic/`, `src/kn/engine/`,
  `src/kn/domains/space/`, `src/kn/contracts/resources/`, `contracts/interchange/`,
  `interchange/inventree/profiles/`, `tests/supply/`, `tests/integration/`.
- Execution path: Add the failing load of one organization that three sources describe as a manufacturer,
  a publisher and a finance company. Then write the tags, replace the fixed lists by the scheme, and
  rebuild the local data after the owner confirms it.
- Acceptance gates: The organization keeps one KN ID and shows the three roles, each with its evidence.
  A source that stops or withdraws one role changes only that role. An unknown role is reported and
  creates no term. A new role and a second scheme load from fixture rows without a code or contract
  change. A merge keeps the roles of both objects once. InvenTree still maps the two company
  flags and reports the roles that it cannot hold. A rebuild gives the same rows. `make ci` and
  `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

The promised results come from the task and from the
[object identity section](../../design/spec.md#object-identity).

- Order and time:
  - Three sources state one organization as manufacturer, publisher and finance company, in every order:
    one KN ID and the same three tags, each with its own evidence.
  - Two sources state the same role and one stops: the tag of the other one stays.
  - A source states a validity interval, also one that has ended: the tag shows it.
  - A late version that lacks a role does not remove the role that a newer version states.
- Recovery:
  - A merge gives the survivor the tags of both objects. A split gives each successor those of its
    records. Both equal a rebuild, also for the native tags of an InvenTree import.
  - A withdrawn capture takes only its own tags away.
  - A repeated load and a rebuild give the same rows.
- Bad input:
  - A code without a concept, and a concept of another scheme or of none: the run reports it, the other
    roles of the record load, and no term and no tag appears.
  - A mapping that gives a classification as one value, as text or with a concept of another scheme is
    refused at admission.
- Scale: a change of one object reads and writes the tags of its family only. An InvenTree import
  does not read the tags that other sources gave.

## Implementation and decisions

- A classification is stated in a field whose ID names its scheme, `classification.<scheme id>`. A
  new scheme therefore needs no contract field. All of them share the policy of
  `semantic.entity_tags.concept_id`. The ID replaces `organization.role` in the interchange
  contract, the InvenTree profile and the coverage matrix.
- The tags are a projection of the claims of these fields (`src/kn/review/tags.py`). Claims already settle
  removals, withdrawals, late pages, merges, splits and rebuilds, so tags need no second rule.
- A tag shows each record that states a classification, whatever its rank. Selection still decides the
  facts that an exchange reads.
- A tag has the key object, concept, source record and method. It is no term of the vocabulary any more,
  because its ID named nothing that a reader could use.
- The seven shared roles are in `core.organization_roles.scheme`. The reviewed space roles stay a
  scheme of their own, because their codes come from a reviewed workbook. An organization can have
  both.
- The interchange value kind `concept` checks the form and the namespace of a concept. A receiver looks
  the concept up in its own vocabulary, so a new role changes no package contract.
- InvenTree keeps its own writer for native tags and crosswalk classes, now by source record.
  `native-tag-claims` replaces it.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/interchange/inventree/imports/classify.py` | Merge two offers of InvenTree, the first with a tag. The tag kept the former KN ID, and a replay wrote the former ID again. Expected: the survivor has it. Root cause: a tag did not name its record. | Fixed: the tag names the record and follows it. `test_a_native_tag_follows_its_object_through_a_merge_and_a_rebuild` |
| D-2 same file | Import again after that merge. Both records wait for the owner, and the import removed the tag although InvenTree still has it. | Fixed: a record that an import read and could not place keeps its tags. The same test failed before |
| D-3 `src/kn/engine/claim_withdrawals.py` | Withdraw the page of a tagged offer. The live database kept the tag without its evidence, and a rebuild did not give it. Root cause: the sweep deleted every row that cites the evidence except entity tags. | Fixed: the sweep deletes the tags. `test_a_withdrawn_page_takes_the_native_tags_that_it_states` failed before |
| D-4 `src/kn/interchange/inventree/imports/classify.py` | Two imports, then withdraw every page of the second. The live tags lack the tag of part 1, and a rebuild gives it from the first import. Rare. Root cause: native tags are no claims, so no receipt tells about them. | Planned: `native-tag-claims`, with this case as its first gate |
| D-5 `src/kn/interchange/inventree/imports/semantic_store.py` | Each import reads every KN ID and evidence ID of the database to validate its tags (`entity_ids`, `evidence_ids`), so its cost grows with other sources. Found by reading the code, not measured. Same root cause as D-4. | Planned: `native-tag-claims`, with a gate on the queries and the IDs that an import reads |
| D-6 `src/kn/review/tags.py` | A classification under a condition has no place in a tag and was ignored without a word. Found in the own review of this change. | Fixed: it counts as `classification_unknown`. `test_an_unknown_role_is_counted_and_creates_no_term` |

## Acceptance evidence

Status: accepted.

| Gate of the task | Check |
| --- | --- |
| Three sources, one KN ID, three roles with evidence | `test_three_sources_give_one_object_three_roles_with_their_evidence`, which also reads them through the lineage |
| A source that stops or withdraws one role | `test_a_source_that_stops_or_withdraws_a_role_changes_only_that_role`, `test_a_late_page_and_another_source_leave_a_current_role` |
| An unknown role is reported, no term | `test_an_unknown_role_is_counted_and_creates_no_term`, and through the command `test_a_mapped_source_classifies_its_objects_and_reports_an_unknown_code` |
| A new role and a second scheme from rows | `test_a_new_role_and_a_second_scheme_need_only_vocabulary_rows` |
| A merge keeps both, each once | `test_a_merge_keeps_the_roles_of_both_objects`, `test_a_split_gives_each_successor_the_roles_that_its_records_state` |
| InvenTree flags and the roles without one | `tests/interchange/inventree/test_company_roles.py`, `test_the_profile_command_reports_the_losses` |
| A rebuild gives the same rows | Each test of `tests/integration/test_object_classifications.py` ends with a rebuild. The InvenTree `signature` now compares tags too |

- `make ci-local`, which runs `make ci`: pass with 3278 unit tests, 781 database tests, the recovery
  history and the SKOS check.
- `make ci-task`: pass with 3358 unit and service tests, 7 heavy tests and 33 tests on the disposable
  InvenTree. Its first run failed: a second InvenTree gate ran beside it, and
  `test_the_live_reviewed_crosswalk_classifies_after_rebuild` still read the removed tag ID. That test
  was corrected after `make ci-local`, which does not run it.
- `make db-rebuild` rebuilt the local database. It held no object.
- `make ci-release` was not run. The group audit runs it.

## Task review

Not required, the group audit reviews it.

## Handoff

Tasks: 225 before and after (193 agent, 32 human). `object-classifications` left the plan and
`native-tag-claims` entered it. `supply-row-writer` waits for nothing now.
