# Test rule for agents

## Work contract

Direct request of the project owner: change the rule in `AGENTS.md` that asks for tests with every
behavior change, so that it agrees with
[what deserves a test](../../guide/development.md#what-deserves-a-test). A second request asked to
harmonize the other rules with it.

## Implementation and decisions

- Reason: the old rule asked for a test with every behavior change, whatever the behavior. The suite
  grew to 6,184 cases that way, and [record 0213](0213-adhoc-test-suite-reduction.md) reduced it.
- The new rule limits tests to data integrity and public contracts and links to the guide, which has
  the definition. A bug fix there still needs a test that fails before the fix.
- Only this rule changed in `AGENTS.md`.
- The guide now has the one rule for bug fixes. A bug outside data integrity and public contracts
  gets no test: its reproduction before and after the fix is recorded. The planning workflow and the
  task review link to this rule instead of asking for a failing regression test for every fix.
- 28 audit tasks in the plan have the gate "every fix starts from a failing regression test". The guide
  says how a fix meets it, so the tasks did not change.
- Failure cases of a planned task keep their tests, because they protect data integrity or a promise.
- Work counts check a scale only where the specification promises one.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- `make lint-md` and `make lint-spec-plan`: passed.
- No code changed, so no test ran.

## Task review

Not required, this is no group audit.

## Handoff

- No plan task was added, removed or accepted.
