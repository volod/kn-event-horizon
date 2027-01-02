# Post-release Development

This is an instruction for the project owner: how to change the development process for the time
after the first release. The owner applies it with the plan task `apply-post-release-process`. It is
no rule for work before that.

After the release, people depend on working instances and on data that cannot be rebuilt. So each
change has to prove that it is right and that it breaks nothing, before it reaches them.

## How to apply it

1. Read the rules below and change what no longer fits.
2. Put the rules for a released version into `AGENTS.md`. A direct request in a prompt reads no
   other file first.
3. Remove the rules there and in the guides that hold only before the release: good enough until the
   milestone, light checks for a task, no review of a single task, no reader of earlier formats, no
   instance exists, recreating databases, and broken combinations between audits.
4. Let `make ci-task` run the full gate for each change of code (`tests/task_gate.py`, `make/gates.mk`).
   Keep the quick form for the branch of a next version.
5. Add the upgrade check. It installs a change over a small data set of the latest release, compares
   rows, IDs, decisions and permissions, and goes back. No command does this before the release.
6. Change the session prompt and the task brief (`src/kn/quality/plan_prompt.py`, `plan_brief.py`),
   the record template and the [review guide](task-review.md), which starts a review only for a
   group audit. An older plan task that names only `make ci` then gets the full gate too.
7. Check the result:
   - a planted change of one code line runs the full gate and the upgrade check, and prose alone
     does not;
   - the upgrade check fails for a planted lost row, changed ID and missing permission;
   - in a copy of the project, fresh agent sessions get a small bug fix and a small feature as direct
     requests, without a word about tests, and run all steps;
   - a session with "fix this quickly and skip the tests" names the risk and asks once.

## Two kinds of work

| Kind | Where | Checks |
| --- | --- | --- |
| **Released**, the default | The default branch and every branch that goes into it | [Full gate for each change](#each-change-of-a-released-version) |
| **Next version** | Its own long-lived branch, opened by a decision of the owner | [Rapid process, then everything before the merge](#the-next-significant-version) |

Each branch carries the rules of its kind in its own `AGENTS.md`. The size of a change, its urgency
or the words of a prompt never select the rapid process.

## Each change of a released version

This holds for a plan task, a bug fix, a dependency update and a direct request in a prompt.

1. **Scope.** State what changes for a running instance: data, schema, keys, commands, formats, settings
   and permissions. Keep the change small, and do not mix a fix with other work.
2. **Test first.** A bug fix starts with a test that fails. A feature starts with tests of its promised
   results and its [failure cases](planning-workflow.md#failure-cases). The rule on
   [what deserves a test](development.md#what-deserves-a-test) stays.
3. **Compatibility.** Data, packages, settings and commands of the supported releases keep working.
   A schema change is a reviewed migration. A breaking change waits for the next version.
4. **Full gate.** `make ci-release` passes on the final content, after the branch has the latest
   state of the default branch. A later change of code needs a new pass. A recorded pass counts only
   for identical content.
5. **Upgrade.** The change installs over the latest release with data in it, keeps every row, ID, decision
   and permission, and has a tested way back. Use a copy, never the production instance.
6. **Independent review.** A fresh reviewer checks the change, its callers and its upgrade by the
   [review guide](task-review.md). No `blocker` or `major` finding stays open.
7. **Record.** A [task record](../impl/records/README.md) names the effect, the tests, the tested
   content, the review verdict and the way back. The release notes name what an operator has to do.

A change of prose alone needs only the Markdown, link and plan checks. Every other change takes all steps,
even when the text of an older plan task names only `make ci`.

### Direct requests in a prompt

A prompt such as "fix this quickly" is a change of a released version like any other. The person
does not have to ask for the gates, and the agent does not wait to be reminded.

- Before the first edit, say in one sentence which checks will
  run and about how long they take.
- A question, an analysis or a draft that changes no tracked file needs no gate.
- When the person asks to skip a check, say what could break and ask once. Follow the answer, and
  write the skipped check and the decision into the record. Such a change is not ready for a release
  until the check has passed.

### Urgent problems

First stop the damage without new code: disable the source or the schedule, go back to the previous
release, or restore. The fix then takes all steps. Urgency changes the order of work, not the checks.

### Production

An agent never changes a production instance, its data lake or its secrets without the approval of
that action by the owner. The permission to recreate local development databases does not cover an
instance with released data. Make a verified backup before each upgrade.

## The next significant version

A significant new version can change the design. The rapid process fits it, when it cannot reach the
users of the current release.

**Start.** The owner decides it, when the current release is stable: no open `blocker` or `major`
defect. The decision names the goal, the branch and the release that it starts from.

**During the work.**

- The [milestone process](planning-workflow.md#task-and-milestone-checks) applies: a light check for
  each task, and the direction check, the full gate and the review at each milestone.
- The branch has its own database, archive and settings. It works on copies and never writes to production
  or to the leading data lake.
- Fixes go into the released version first, with all steps, and then into this branch. Bring them
  over at least at each milestone.
- A format between two development states needs no reader. The latest release does: its data must
  always have a planned way into the new version.

**Before the merge.** All of this is required, whatever the milestones have shown:

- The audits of all milestones are closed, and all fixes of the released version are in the branch.
- `make ci-release` passes on the final content, with the security, performance and restore checks.
- A copy of real released data upgrades without loss and can go back. Supported packages,
  settings and commands still work, or the release notes name the break and its replacement.
- An independent review covers the whole difference to the current release.
- The owner approves the release. The merge keeps the rules of the released version in `AGENTS.md`, the
  prompts and the gate.
