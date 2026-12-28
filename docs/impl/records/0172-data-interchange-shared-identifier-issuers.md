# Shared identifier issuers

## Work contract

```markdown
#### shared-identifier-issuers

An instance cannot import an organization of another producer when it knows the same LEI from a
different source.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0167](records/0167-data-interchange-foreign-identity-attributes.md), discovered
  work D-2. Observed: two producers each export an organization with one LEI. The second import is
  refused with `the package identity needs review`. `identity_observation` in
  `src/kn/interchange/import_identity.py` takes the producer of the package as the issuer of the
  identifier, and the registry refuses one identifier with two issuers.
- User-visible outcome: Two sources that state one authoritative identifier give one object.
- Scope boundary: The issuer of an authoritative identifier in package import. An identifier whose
  namespace is private to its producer never links objects of two producers. The match profiles do not
  change.
- Data and artifact paths: `src/kn/interchange/import_identity.py`, `src/kn/identity/matching/`,
  `tests/interchange/`, `tests/integration/test_foreign_identities.py`.
- Execution path: Add a failing import of one LEI from two producers, and from a local source and a
  producer. Then define which namespaces have an issuer of their own, and define the result for
  identifiers that the journal already holds with a producer as the issuer.
- Acceptance gates: In each order of arrival the organization and its parts get one KN ID. Equal
  values in a private namespace of two producers stay two objects. A repeated import adds nothing, and
  a rebuild, also of an earlier journal, gives the same objects and claims. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 166 tasks, 144 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=129, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=156, MODEL=10. Work started
from revision `2f05791`.

- Order and time:
  - Two producers state one LEI, in both orders. The organization and its part get one KN ID.
  - A local source registers the LEI under an issuer name of its own, before or after a package.
  - Two producers state one value of a private namespace, in both orders. Two objects.
- Recovery:
  - A repeated import adds nothing, and rebuilds give the same objects, claims and journal.
  - The journal holds an LEI with a producer as the issuer. Its package repeats and rebuilds without
    a new event, and another producer and a local source still find the object.
  - An earlier importer archived the second producer's package and then refused it. A rebuild completes
    it on the same object. Found during implementation.
  - An own package from before another producer brought the same private value repeats without an event.
  - An own package arrives after another producer brought the same private value. It keeps its KN ID.
- Bad input:
  - An own package states an LEI that another object holds. It is still refused.
  - An instance that holds one private value for two objects exports both. The next reader keeps two
    objects, and the instance reads its own export.
  - One observation states an identifier twice with two issuers. Still refused.
- Scale: The issuer lookup reads only the holders of the identifiers in the package, through the index
  of the registry. No case of its own.

## Implementation and decisions

- **Public namespaces.** `src/kn/identity/issuers.py` lists `lei`, `gtin`, `cospar` and `norad` with
  their authority. In these the stated issuer takes no part, because a local source names the authority
  in its own words. A tax ID is not public: nothing guarantees that a producer states its jurisdiction.
- **Private namespaces.** Equal values of two issuers are two identifiers. The registry refused the
  second one before, so the second gate needed this rule in `state.py`, `transitions.py` and
  `registry.py`. It holds for local sources too: such a value went to a review and now links nothing.
- **Issuer of a package.** `src/kn/interchange/import_issuers.py` replaces `registered_issuers`. A new
  public identifier records the authority. A private one records the producer, or in an own package the
  issuer under which the listed object holds it.
- **Earlier journals.** The issuer is part of the request digest. A public identifier that the journal
  holds with the producer as the issuer keeps it, so its package repeats without an event.
- **Export.** The contract has no issuer. A private value that two objects hold under two issuers is
  exported as `source_qualified`, because the next reader would otherwise join the two objects.
- **Other readers of the issuer.** The queue review and the calibration pairs follow the same rule.
  Without it two records of one LEI would be a negative pair.
- **Outside the listed paths.** `src/kn/identity/`, `src/kn/review/identity.py` and
  `src/kn/interchange/export/query.py`, for the reasons above. The database cases are in the new
  `tests/integration/test_shared_identifiers.py`, because of the size aim.
- **Changed tests.** Two cases expected that another issuer name of one LEI is refused:
  `test_authoritative_identifier_validity_and_issuer` now expects the link, and the issuer case of
  `test_authoritative_merge_refuses_mismatched_or_inactive_proof` moved to
  `test_a_merge_proof_follows_the_same_rule`, which keeps the refusal for a private namespace.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `export/query.py` | A probe imported the scripted InvenTree instance and exported it: `$/identifiers/0/namespace: schema: use the required pattern`. The natural keys use namespaces such as `part.mpn`. Such an instance cannot export its objects. Older than this task | New task `natural-key-export`: the export succeeds, and an own import of it changes no object |
| D-2, `object-identity`, `issuers.py` | A probe imported one LEI in upper case and, from another producer with another name, in lower case: two organizations without a review. `organization.lei` beside `lei` and a GTIN of another width compare the same way, by reading the code | New task `public-identifier-spellings`: one KN ID for each pair of spellings, in each order |
| D-3, `data-interchange`, `import_issuers.py` | A probe imported one private value from `hub` and from another producer under another name: two organizations. With one name it needs a review. The contract carries no issuer, so a relayed object can become two. Before this task the second import was refused | New task `identifier-issuer-exchange`: a relayed private identifier gives one object |
| D-4, `data-interchange`, `export/query.py` | An own package merges two objects that share a private value. The export of the instance is refused with `a merge needs a shared authoritative identifier`, also without another holder of the value. With one, the value is `source_qualified` and proves nothing either | Task `reexport-merge-proof` updated: its gate checks a private proof with and without another holder |
| D-5, `object-identity`, `calibration/pairs.py` | Two records of one LEI under two issuer names were a negative pair for calibration | Fixed. `test_calibration_pairs_follow_the_same_rule` fails without the change and passes |

## Acceptance evidence

Status: accepted.

Before the change 10 of the 11 first database cases failed. Some of those failures came from
mistakes in the fixtures, which were corrected together with the change. The case that already
passed is the refusal of an own package with the LEI of another object. The refusal of a second LEI
is the one that record 0167 observed.

| Gate | Evidence |
| --- | --- |
| One KN ID for the organization and its part in each order of arrival | `test_two_producers_state_one_lei` and `test_a_local_source_and_a_producer_state_one_lei`, two orders each. They use the supplied profiles marked as calibrated, because an uncalibrated profile leaves the part to a review (`package-identity-decisions`). The LEI needs no calibration |
| Equal private values of two producers stay two objects | `test_a_private_value_of_two_producers_names_two_objects`, both orders, and the own package and export cases beside it |
| A repeated import adds nothing, and a rebuild gives the same objects and claims | Each case repeats its packages and rebuilds twice, comparing claims and journal |
| The same for an earlier journal | `test_an_earlier_journal_with_the_producer_as_the_issuer`, and `test_a_rebuild_completes_a_package_that_was_refused_for_its_issuer` for a package that an earlier importer archived before it refused it |
| Defects are noticed | 10 planted defects. 9 failed a test, and the last one after an assertion was added for it |
| `make ci` | Exit 0, 4234 unit tests passed |
| `make ci-task` | Exit 0, 1538 selected tests passed |
| Identity, matching, review, rebuild, lineage, integrity and InvenTree database tests | 102 passed |
| Database tests that import or export packages or use identifiers | 181 passed on the final tree |
| Heavy tests of package import, reordering, identity resolution and write scale | 4 passed |

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 166 before (agent 144, human 22; CLEAR 129) and 168 after
(agent 146, human 22; CLEAR 131). This task left the plan. `natural-key-export`,
`public-identifier-spellings` and `identifier-issuer-exchange` joined the group and the `Requires` of
`compact-keys-implementation-audit`. `reexport-merge-proof` got more evidence and a wider gate. Next
agent task: `package-identity-decisions`. The capability `data-interchange` keeps its status.
