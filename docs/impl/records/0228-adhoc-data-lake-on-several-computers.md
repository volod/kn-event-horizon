# One data lake on several computers

## Work contract

Direct request of the project owner. Development goes task by task, but the computer changes from
time to time. Two needs:

1. After a `git pull` the environment, the schema or the data can be absent or outdated. KN detects
   this and rebuilds from the local data lake, from a copy on a USB disk, or by a new extraction.
2. A new extraction is not always the best way. A simple command forms the raw data layer and joins
   the lakes of several computers: facts that exist twice, and corrected metadata where the last one
   wins. Later the same mechanism can serve production data lakes and dashboards.

This change covers the analysis, the specification and the plan. No product code changes.

## Implementation and decisions

- The [specification](../../design/spec.md#one-data-lake-on-several-computers) defines the data
  lake, its two commands, the rule for each kind of data, parted histories, the server and protected
  formats.
- The data lake is more than the raw archive. KN IDs are random and live in the identity log, and decisions
  live in their journals, so all of them travel together.
- Work that goes from computer to computer gives one history, and the older side catches up. A
  forgotten sync parts it. Then one identity log leads, and the captures of the other side are
  replayed onto it. Facts and identity logs are never joined. Earlier work joined whole instances by
  packages, and each fix showed the next defect, until
  [record 0179](0179-data-interchange-instance-exchange-removal.md) removed it.
- "The last one wins" holds for review decisions and for the state of a source. It does not hold for
  two kinds of data. Captures are evidence, so both stay. A withdrawn capture stays removed, because
  an older disk would otherwise bring back content that KN may no longer keep. Corrected mappings
  and curation come from Git.
- KN never starts a new extraction by itself. It costs the request budget of the source and cannot
  bring back an earlier state.
- Formats of the archive and the journals could change freely until now, because no real data
  existed. From the first real capture a change needs a one-time conversion. Otherwise each change
  would force a new extraction. The evaluation of the raw archive promised a reader for old and
  current metadata, while the code and the text above it accept only the current version. The
  evaluation now says the same.
- The group `data-lake` stands after `data-integrity` and before `source-acquisition`, so the
  commands exist before the first real capture. `data-lake-status` has no prerequisite and can start
  earlier.
- `server-data-lake` in `operations-hardening` reuses the sync for the first fill and later updates
  of a server. The backup of the durable inputs is a copy of the lake.
- Until the commands exist, the [manual steps](../current/raw-archive.md#move-to-another-computer-by-hand)
  are safe.

## Discovered work

The evidence comes from throwaway database tests with the mapped fixture. Two sets of directories
played the two computers. The tests were removed.

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/` | The archive is copied without `identity/`. Rebuild: exit 0, `verified`, the same facts, and a new KN ID for each object. No report. Decisions that name the objects lose their target. Root cause: nothing ties the archive to its journals. | `data-lake-sync`: both computers have the same KN IDs, and `data-lake-status` names an archive without its journals |
| D-2, `src/kn/engine/replay_order.py` | Two computers load one source, and their archive folders are copied together. Rebuild and `kn raw verify`: `verified`. The facts hold only the first computer, and the batch of the second one is left out as a failed load. Impact: silent loss. Two logs in one file: exit 1, `E_INPUT`, no reason. | `data-lake-parted-histories`: both directions give the facts of one computer that fetched all pages, and captures that no log names are reported |
| D-3, `src/kn/engine/` | The database holds January and February. Archive and journals of January are restored. Rebuild: exit 0, `verified`, and February is gone without a report. | `data-lake-sync`: a database that holds more than the lake is not rebuilt |
| D-4, `src/kn/archive/catalog.py` | The directory of a source is its ID, such as `space:example`. exFAT, FAT32 and NTFS do not allow a colon, and external disks often use them. Read from the code and the file system rules, not tried on a disk. | `data-lake-sync`: file names on the disk pass a check against the refused characters |
| D-5, `src/kn/engine/` | `kn source replay` of a foreign capture: a newer one loads with the leading KN IDs and survives a rebuild, the same content adds nothing, and an older one is `skipped`. Its history is then missing. | `data-lake-parted-histories`: a newer, an older and an equal state |

## Acceptance evidence

Status: accepted. The change is documentation only.

- `make ci-task` passes. It reports prose changes only and runs no pytest.
- The probe of a full copy supports the design: the second computer rebuilt the same rows and KN
  IDs, loaded a newer page, and the first computer got the same state back.
- Not tried: a real external disk, large archives, and decisions on two sides.

## Task review

Not required: a direct request for planning without code. The new group ends with its own audit.

## Handoff

Tasks: 214 before, 219 after (agent 190 and 195, human 24 and 24). New: `data-lake-status`,
`data-lake-sync`, `data-lake-parted-histories`, `data-lake-implementation-audit` and
`server-data-lake`. No capability changes its status. The changed capabilities are `raw-archive` and
`operations-hardening`.
