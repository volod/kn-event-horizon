# Superset Test Section

## Work contract

Direct request of the owner on 2027-01-02: regular tests must not use Superset, because its start takes
too long. Superset gets a separate test section that runs in a milestone audit if needed, or on
request.

## Implementation and decisions

- **State before.** No regular test or gate started Superset. That was not written down, and the
  check of the service was the command `make superset-verify`, which needed a service that already
  ran.
- **Own section.** `make test-superset` replaces that command. It starts what is missing, tests the
  service and leaves the database and Superset as it found them.
- **If needed.** The test is not in `make ci-release`. After a change of the service `make ci-task`
  names it as open and does not run it, so the audit knows when it is needed. The rule is in
  `AGENTS.md` and the
  [planning workflow](../../guide/planning-workflow.md#task-and-milestone-checks). The audit of
  `first-path` names it, because that group built the service.
- **Regular tests that stay.** They read the files of the service and check its database login. They
  need no Superset.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- `make test-superset` started the stopped service, passed all eight checks in 68 s and stopped it again.
  A failed check gives a failed command and still stops the service, shown with stubbed functions.
- `make ci-task` passed with Superset stopped: 3,311 unit tests and 66 database cases. Superset was still
  stopped afterwards, and the gate named `make test-superset` as open. An earlier run stopped at the
  format and type checks of the new code, which are fixed.
- Left to the milestone: `make ci-release` and `make test-inventree`.

## Task review

Not required, the group audit reviews it.

## Handoff

No plan task was added or removed: 209 tasks.
