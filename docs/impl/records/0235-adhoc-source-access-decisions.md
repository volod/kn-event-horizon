# Decision on further source access

## Work contract

Direct request of the project owner: the last section of the plan holds tasks in which the owner
gives a personal account or commercial access for the sources that KN cannot use in full. The owner
decides after the implementation and before the release if such access is needed. The tasks are
separate and cover the sources of all domains. This change covers planning only.

## Implementation and decisions

- The new group `source-access` is the last of the plan. It has nine human tasks: one for free accounts
  and one for paid access or written consent in each of microelectronics, space, AI and robotics, and
  distributed edge, and one for BigQuery in GDELT.
- One task holds several sources, because an account takes minutes and the owner can decide on a
  list in one session. Each source still gets its own decision. Free and paid access are separate,
  because paid access needs a budget or a contract.
- The plan check wants a prerequisite before its dependent, so `approve-release` cannot name tasks
  of the last group in `Requires`. Its acceptance gate names the group instead.
- `provide-supply-source-access` stays where it is. Six crawlers of `supply-crawlers` need its accounts
  and saved pages before they can be built. These crawlers still do not gate the release.
- The sources come from the catalogue and the proposal files in `domains/`. Most access conditions there
  are unverified, so each task starts with an update of its list.

## Discovered work

None.

## Acceptance evidence

Status: accepted. The change is documentation only.

- `make lint-spec-plan` passes: every prerequisite stands before its dependent, and the new group is
  the last of the plan.
- `make ci-task` passes on the tree that also holds the decisions of record 0234. `make ci-release` was
  not run, because no code changed.

## Task review

Not required: a direct request for planning without code.

## Handoff

Tasks: 216 before, 225 after (agent 193 and 193, human 23 and 32). No capability changes its status.
The next human task stays `review-microelectronics-samples`.
