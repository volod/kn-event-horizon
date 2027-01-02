# Superset Service

## Work contract

```markdown
#### superset-service

Dashboards need a pinned, bilingual, read-only BI service.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Dependencies: A pinned Superset release that bundles a `uk` catalog.
- User-visible outcome: Superset runs with `en` and `uk` enabled, its own `superset` metadata
  database, a read-only `analytics` connection, and SQL Lab restrictions.
- Scope boundary: The service, roles, the overlay catalog for missing critical strings, and
  configuration. The proxy comes later, so Superset binds only to the internal network until then.
- Data and artifact paths: `deploy/superset/`, `deploy/compose.yaml`, `deploy/versions.yaml`.
- Execution path: Pin by digest, check the language switch, and test that the read-only role cannot
  reach other schemas.
- Acceptance gates: Both locales render. SQL Lab cannot read `raw`, `evidence`, or domain schemas
  directly. Timeouts and row limits apply through database roles.
- Documentation target: A new `current/dashboard-platform.md` page listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- **Row limit, decided by the owner on 2027-01-02.** The gate says that row limits apply through
  database roles. PostgreSQL has no such setting. The owner chose the proposed split: the role
  `kn_analyst` limits time, temporary disk space and sessions, and the Superset server configuration
  caps the rows. The [specification](../../design/spec.md#space-dashboards) says so now. Views that
  return only N rows were the alternative; totals over them would be wrong in silence.
- **Release.** Superset 6.1.0 is the newest stable release. 7.0.0 had only release candidates.
- **Derived image.** The official image has the `uk` catalog only as source and no PostgreSQL driver.
  The pin by digest stays on the official image, and a test compares it with the `FROM` line.
- **Overlay catalog.** Unchecked upstream guesses are left out, because a wrong text is worse than an
  English one. The overlay gives the viewer, account and SQL Lab screens their Ukrainian texts.
- **Host access.** The task asks for the internal network only, while the audit of this group spoke of
  loopback ports. The service has no host port. The page describes a temporary loopback view, and the
  trial and the audit name it.
- **`raw`.** KN has no schema `raw`: the raw archive is files. The check covers every schema that the
  database has.
- **Service test.** It is in no regular gate. Record 0241 gives it the target `make test-superset`.

Current behavior is described in the [dashboard platform](../current/dashboard-platform.md).

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| SUP-01 `superset_config.py` | SQL Lab accepted `SET statement_timeout = 0`, because Superset does not count `SET` as a change. A user could switch the time limit of the role off | Fixed. Only queries run, and `set_config` is forbidden. `make test-superset`, check "queries only" |
| SUP-02 `superset_config.py` | Two SQL Lab queries at the same moment right after a start: one failed with `'NoneType' object has no attribute 'push'`. Superset prepares its query task at the first use, without a lock | Fixed. The task is prepared at the start. No such error in the log after the next two starts with the parallel checks |
| SUP-03 `bootstrap.py` | The login page stayed English for a Ukrainian visitor, because Superset gives the texts only to a signed-in user | Fixed. An anonymous visitor may read the texts and nothing else. Checks "language uk" and "anonymous visitor" |
| SUP-04 `uk_formats.json` | Month names on time axes were English on Ukrainian pages. Superset has one date format for all languages | Fixed. Each page gets the format of its language. Seen in the browser |
| SUP-05 Superset code | Some viewer texts are English in the code of Superset and no catalog reaches them ([language gaps](../current/dashboard-platform.md#language-gaps)) | `bilingual-acceptance-suite`: each text is translated, avoided or a release blocker |
| SUP-06 upstream catalog | Checked upstream texts are often machine translations, and a dashboard has two names. The frequent wrong ones are corrected in the overlay | `review-ukrainian-terminology`: the review covers the merged catalog |
| SUP-07 `superset_config.py` | Cookies over plain HTTP, ignored forwarded headers and a login limit for each process. All three need the proxy | `reverse-proxy-auth`: secure cookies, the address of the client and one login limit are in its gates |

## Acceptance evidence

Status: accepted.

- **Both locales render.** Chrome opened the login page, the lists, a throwaway dashboard with two
  filters and four charts, the chart editor and SQL Lab in `en` and `uk`. Screenshots are in
  `$DATA_DIR/e2e/superset-service/`. The dashboard was deleted afterwards.
- **Closed schemas, limits and roles.** `make test-superset` passed all eight checks on the final
  service. As `Admin`, PostgreSQL refused every schema but `analytics`. A longer result stopped at 10,000
  rows, and PostgreSQL stopped a slow query after 30 s.
- **Repeat.** `make superset-up` ran several times on the same metadata database. A test shows that a
  repeat keeps its content.
- **Memory.** 0.37 GB after the start and 0.45 GB after the checks, below the budget of 3 GB.
- **Gate.** `make ci-task` passed with 3,311 unit tests and 66 database cases. Its first run failed
  on the stored help text of `kn db`, which has the new action `superset`; the text was updated.
- **Left to the milestone.** `make ci-release` and `make test-inventree`, which the changed
  `deploy/versions.yaml` selects. No InvenTree pin changed.

## Task review

Not required, the group audit reviews it.

## Handoff

Tasks: 210 before, 209 after; agent lane 177 before, 176 after. No new task: three open tasks took
the findings SUP-05 to SUP-07. `first-path-trial` has no open requirement now and is the next agent
task. The capability `space-dashboards` stays planned, because its marts and dashboards are open.
