# Database role separation

## Work contract

```markdown
#### database-role-separation

Every `kn` command connects as the database superuser, so the loader and reader roles protect
nothing outside the tests.

- Serves: `runtime-platform` -- [Runtime platform](../design/spec.md#runtime-platform)
- Agent status: CLEAR
- Discovered in: [Record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-35, L-120
  and L-124
- Dependencies: Observed: `kn_load_env` in `scripts/shared/common.sh` puts the superuser into
  `KN_DATABASE_URL`, and no role can log in. The loader role holds `UPDATE` and `DELETE` on
  `evidence.claims`, which no writer changes. The bootstrap grants what it declares and leaves an extra
  table grant or role membership in place, and `make db-verify` does not report the membership.
- User-visible outcome: A command can do in the database only what its work needs, and extra rights are
  removed or reported.
- Scope boundary: Login roles for administration, loading and reading, their secrets, the grants of
  append-only tables, and the convergence and check of grants and memberships. Dashboard and proxy users
  belong to `reverse-proxy-auth`. No row-level security.
- Data and artifact paths: `src/kn/db/platform.py`, `src/kn/db/verification.py`,
  `src/kn/db/connection.py`, `scripts/shared/`, `tests/integration/test_roles.py`.
- Execution path: Start with failing tests: a load that tries DDL, a loader that updates a claim, and
  a planted grant and membership. Declare for each table whether rows can change. Then connect each
  command with the role of its work, and keep the superuser for bootstrap and rebuild.
- Acceptance gates: An ordinary load, a review and a read run without the superuser. The loader
  cannot run DDL or change a stored claim, and the reader cannot write. A planted grant and a
  planted membership are removed or fail `make db-verify`. No secret appears in a log or a URL.
  `make ci` and `make ci-local` pass.
- Documentation target: [Runtime platform](current/runtime-platform.md).
```

## Failure cases

- Order and time. Concurrent bootstrap must preserve the same logins and rights (test_bootstrap). A
  review must resolve an immutable target without needing permission to update it (test_review_operator).
- Recovery. A repeated deployment must remove or report an extra grant and membership. Check both
  before and after convergence in test_roles.
- Bad input. Reject credentials in a URL, missing or empty secrets and privileged account
  substitution without logging credentials (test_governance). Real loader and reader logins must
  refuse DDL, forbidden changes to claims and writes by readers (test_roles).
- Recovery also covers the identity writer lock, failed seed rollback and reviews of targets that
  can be deleted (test_roles, test_rebuild, test_review_operator).
- Scale. Verify rights across all deployed tables using catalogs without reading stored histories.
  Check an extra privilege on an existing object in test_roles.

## Implementation and decisions

Use the existing postgres administrator for deployment and guarded rebuild. The ordinary engine
defaults to kn_reader. Load, replay, review writes, retention and identity work use kn_loader.
InvenTree plan and apply can settle pending changes. The two logins inherit the matching schema
groups. The Make environment supplies an address without credentials and three password file paths.
An administrative CLI upgrade or rebuild sets the cluster passwords through libpq. Clone setup shares
them.

The common table policy starts with SELECT and INSERT. Markers are read-only and existing writers
determine the separate UPDATE and DELETE lists. Catalog ACL and membership comparisons replace the
old verification probe, which required owner access. The integration tests still exercise owner
defaults on future objects, existing tables and real login sessions. The surviving refusal checks
cover both missing and excessive grants and ownership changes. Bootstrap restores local grants and
missing memberships. Unexpected memberships fail verification so a deployment cannot silently change
another cluster user's access.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 runtime-platform, Makefile and db/connection.py | satcom-import and kn_db_govern supply postgres. The engine even stores the password in its URL. The common connection path must choose the command's login and keep its secret separate. | Fixed. URL rejection and private file tests pass. CLI session_user checks and the database log inspection below passed. |
| D-2 runtime-platform, db/platform.py and verification.py | Grants include UPDATE and DELETE for claims. Bootstrap adds grants and verification only probes a new table. Existing grants and memberships can leave a writer able to change history. Check the actual policy. | Fixed. test_roles covers the real loader and reader, default and existing ACLs, column grants, grant options, PUBLIC and membership options. The Make checks below reproduced both refusals. |
| D-3 runtime-platform, review/targets.py | resolve asks for FOR UPDATE on every target. PostgreSQL requires UPDATE for this lock, which prevents a restricted writer from reviewing immutable data. Preserve locking for mutable targets and allow immutable reviews. | Fixed. Skip row locks on append-only targets under review coordination. test_ordinary_import_review_and_read approved an imported terminal. See D-9 for deletions. |
| D-4 runtime-platform, local bootstrap | make test-integration stopped before collection. A read-only verify reported contract digest drift on the existing development volume. The guard correctly protects older local data. | False alarm. A fresh isolated Compose project under DATA_DIR/database-role-separation/0191 bootstrapped without changing that volume. |
| D-5 runtime-platform review acceptance, evidence/lineage.py | The new CLI review of a SATCOM terminal failed in authorize with TypeError for a date. jsonable converted timestamps but left SQL calendar dates in the proposal. Encode them as ISO dates so the reviewer can see and approve the row. | Fixed. jsonable now formats dates as ISO strings. The same SATCOM review reached approval and committed. |
| D-6 runtime-platform, test_rebuild.py | The rollback fixture tried an UPDATE on append-only satcom_imports and stopped at permission denied before raising its intended seed error. Exercise an allowed insert and retain the original rollback assertions. | Fixed. test_seed_failure_restores_all_schemas_even_if_caller_catches_it reached the injected error and restored the sentinel and catalog. |
| D-7 runtime-platform, db/privileges.py | ACL checks skip the owner. Transferring public or database ownership to a login can give it CREATE without an explicit grant. Check owner identity as well as grants. | Fixed. Verify the database and schema owners explicitly. The public owner regression failed before the check and passed afterwards. |
| D-8 runtime-platform, identity/checkpoint.py | A real curated source run failed with E_DATABASE. PostgreSQL reported permission denied on LOCK TABLE identity.lifecycle_events IN SHARE ROW EXCLUSIVE MODE. Keep the lock against concurrent SQL writers without granting event mutations or general table maintenance. | Fixed. A fixed schema-owner function takes just this lock. The loader holds ShareRowExclusiveLock, the reader cannot call it, and test_citations_capture_conflict_and_rebuild passed with the actual loader. |
| D-9 runtime-platform, review/targets.py | Permission inspection found three review targets with DELETE but no UPDATE (redirects, selection_outcomes, review_items). Skipping their lock would allow deletion during direct review. A shared table lock can exclude deletion without a new grant. | Fixed. test_review_excludes_deletion_of_a_replaceable_target saw no ShareLock before the fix and confirmed it afterwards. Updates still use FOR UPDATE. |
| D-10 runtime-platform, db/privileges.py | The first make ci reported complexity 18 for _schemas after the ownership check. Separate the public schema check to keep the policy readable and within the gate. | Fixed. The public owner and CREATE rules have their own function. make complexity-gate and make ci passed. |
| D-11 runtime-platform, db/governance.py | The first make ci-local failed test_verification_refuses_damage_and_a_contract_left_behind. An unregistered table triggered the new ACL error before the expected schema registration diagnostic. Check the installed structure before object privileges. | Fixed. The unchanged test_registry assertion passed on both unregistered tables after restoring check order. |
| D-12 runtime-platform, operations.py | A failed first upgrade on digest drift rolls back login creation. A subsequent guarded CLI rebuild could create LOGIN roles without passwords because only upgrade called provision_logins. The configured admin must provision both paths. | Fixed. The CLI dispatch test now sees two calls. A new empty scratch database passed db rebuild, then db verify and review replay with the administrator password path removed. |
| D-13 runtime-platform, rebuild guide | The recovery guide counted ten schemas but platform.json declares twelve, and listed only the invalidation function. Document the full governed set and lock function cleanup. | Fixed. Compared the guide with platform.json and _drop_schemas. |

## Acceptance evidence

Status: accepted.

- Before implementation, the role suite reported 31 failures and the connection and shell checks
  reported seven. The isolated cluster used the pinned Compose stack, project kn-roles-0191 on
  loopback port 25491. Evidence lives under `$DATA_DIR/database-role-separation/0191/` and
  `$DATA_DIR/test-runs/`. No owner data was reset.
- On this cluster `make db-verify` failed with an extra UPDATE on evidence.claims and passed after
  `make db-upgrade`. It separately failed after granting kn_evidence_reader to kn_loader and passed
  after explicit revocation. A comparison of PostgreSQL logs with all three passwords found no
  match.
- `make test-integration` for roles, review, curated loads and seed rollback passed 61 cases, then
  the focused deletion lock test passed. `make test-heavy TESTS="tests/engine/test_snapshot.py
  tests/engine/test_prefetched_run.py tests/integration/test_identity_database.py
  tests/integration/test_rebuild_cli.py tests/integration/test_rebuild_interrupt.py"` passed all six
  selected cases, including killed rebuild recovery.
- `make ci` passed static checks and 5,017 lightweight tests after D-10.
- After D-11, `make ci-local` passed 5,017 unit cases, 499 integration cases, the isolated durable
  history and all Apache Jena RIOT checks. Recorded at 2026-12-30T10:14:08Z.
- For recovery after a failed first upgrade, an empty scratch database passed `kn db rebuild`, then
  `kn db verify` and `kn review replay` after removing the administrator password path from the
  environment.
- `make ci-task` reused the matching 2026-12-30T10:14:08Z group pass, passed the static checks and
  ran `make test-inventree` on the disposable pinned 1.7.6 stack. All 26 adapter tests passed. No
  required gate was skipped. The group audit owns `make ci-release`.

## Task review

Not required, the group audit reviews it.

## Handoff

198 tasks became 197, with 174 agent tasks reduced to 173 and 24 human tasks unchanged. The
runtime-platform registry entry remains shipped. Removed this task from the forward plan and the
prerequisites of documented-limits-implementation-audit. No new plan task or human prerequisite.
