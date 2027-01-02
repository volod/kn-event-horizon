# Dashboard Platform

Superset is the BI service of every domain. It reads the schema `analytics` and shows its interface in
English and Ukrainian. This page serves the [space dashboards](../../design/spec.md#space-dashboards)
capability. The marts, the dashboard generator and the reverse proxy are in the
[forward plan](../plan.md), so `analytics` has no table yet.

## Commands

| Command | Behavior |
| --- | --- |
| `make superset-up` | Runs `make db-up`, creates missing secrets, the login and the database `superset`, builds the image, prepares the metadata database, starts the service and waits until it is healthy. Takes about 30 s with a cached image. Repeat it after a change below `deploy/superset/`; dashboards and users stay. |
| `make superset-down` | Removes the container. Dashboards, users and saved queries stay in the database. |
| `make test-superset` | Tests the real service, as listed under [Verification](#verification). Starts the database and Superset when they are not running, and then stops them again. Takes over a minute with the start. No regular test or gate runs it. |

`make db-reset` deletes the whole PostgreSQL volume, so it also deletes the dashboards and users of
Superset. `make db-rebuild` changes only the KN schemas.

The admin signs in as `admin` with the password in `$DATA_DIR/secrets/superset-admin-password`.
`make superset-up` applies that file each time, so a new password goes into the file. The other secrets
there are `superset-password` (metadata database), `superset-secret-key` (sessions) and
`analyst-password`. Each is created with a random value.

## Service

`deploy/superset/Dockerfile` starts from the official Superset 6.1.0 image, pinned by digest in
`deploy/versions.yaml`. The official image lacks two things that KN needs, so the local image adds them:

- the PostgreSQL driver, at the version that Superset pins itself, checked by hash;
- the compiled Ukrainian catalog. The official image has only its source, and shows English for every
  language.

The container runs as the host user with a read-only file system, no capabilities and at most 3 GB of
memory; it uses about 0.45 GB when idle. All lasting state is in the metadata database, which belongs
to the login `superset`. That login cannot connect to `kn`, and `kn_analyst` cannot connect to
`superset`. There is no Redis and no worker: queries run in the web process.

Superset has no host port. Only the containers of the network `internal` reach it, until the plan task
`reverse-proxy-auth` puts a proxy with TLS in front.

### Temporary view

To look at Superset from a browser on this computer, start a forwarder on a loopback port and stop it
afterwards. It uses the Caddy image that `deploy/versions.yaml` pins:

```bash
docker run --detach --rm --name kn-superset-view --network kn-event-horizon_loopback \
  --publish 127.0.0.1:18088:8080 \
  caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 \
  caddy reverse-proxy --from :8080 --to superset:8088
docker network connect kn-event-horizon_internal kn-superset-view
# Open http://127.0.0.1:18088, then:
docker stop kn-superset-view
```

With another `COMPOSE_PROJECT_NAME`, the two networks carry that name.

## Limits

SQL Lab and every chart connect as `kn_analyst`. The login belongs to the group
`kn_analytics_reader` only, so PostgreSQL itself refuses every other schema, whatever the Superset
roles say. `src/kn/db/analyst.py` gives the role its limits, and `make db-verify` fails when they
change.

| Limit | Value | Enforced by |
| --- | --- | --- |
| Time of a statement | 30 s | Role |
| Idle transaction | 60 s | Role |
| Temporary disk space of a session | 1 GB | Role |
| Sessions at the same time | 20 | Role |
| Rows of a result, a chart or an export | 10,000 | `SQL_MAX_ROW` in `deploy/superset/superset_config.py` |
| Kind of statement | Queries only | Rights of the role, and the query check in the same file |

PostgreSQL has no row limit for a role. The row cap therefore holds for everyone who uses Superset, also
the admin, and not for somebody who takes the password of `kn_analyst` and connects without it.

A PostgreSQL session may change its own time limit. Superset allows `SET` by default, so the query check
refuses every statement that is not a query, and `set_config` is a forbidden function.

Names of schemas and tables are visible to the role, as for every PostgreSQL login. Their rows are not.

## Roles

`deploy/superset/bootstrap.py` writes the roles on each `make superset-up`. A change of a role in the
interface does not last.

| Role | Rights |
| --- | --- |
| `analyst_read` | Opens dashboards and charts, queries `analytics` in SQL Lab, saves its own queries. Changes no dashboard, chart or dataset |
| `dashboard_author` | The same, and creates and changes dashboards, charts and datasets. No file upload |
| `Admin` | The built-in administrator role of Superset, called `admin` in the specification |

A visitor who is not signed in may read only the interface texts, which the login page needs. The
`analytics` connection has a fixed UUID (`CONNECTION_UUID`), so that an exported dashboard fits every
installation. Its password stays in the secret file, and the metadata database does not hold it. The
same login and file work for another database on this server, such as a disposable trial database:
add a connection `postgresql+psycopg2://kn_analyst@postgres:5432/<database>`.

## Languages

The language menu offers English and Ukrainian. `deploy/superset/catalog.py` builds the Ukrainian
catalog with the image:

- It takes the upstream entries that are checked and keep their placeholders, 3,184 of 4,597. Upstream
  also has about 1,000 unchecked guesses, and many are wrong: "Edit user" became "Edit query". Those
  are left out.
- It puts the overlay `deploy/superset/uk.po` over them, about 245 texts of the login page, accounts,
  lists, dashboards, filters, exports and SQL Lab. The build stops when an overlay text is incomplete
  or when Superset no longer uses it, so an upgrade shows what to review.
- Dates and numbers in charts follow `uk_formats.json` on Ukrainian pages. Superset itself has one
  format for all languages.

### Language gaps

The screens of a chart author, such as the options of rare chart types, still show English where no
checked translation exists. These texts of viewer screens are English in the code of Superset 6.1.0 and
no catalog reaches them. The plan task `bilingual-acceptance-suite` settles each of them:

- the heading "Data error" of a chart whose query fails;
- `N/A` and `<NULL>` for a missing value in tables, filters and legends;
- the age of a chart in its menu, such as "a few seconds ago";
- the page counter of lists, such as "1-4 of 4", and "No Matching Rows" and "Untitled Query" in SQL Lab;
- error texts of a SQL Lab query, because its task does not know the language of the user.

## Configuration

`deploy/superset/superset_config.py` is part of the image. Besides the limits and languages it
blocks every request of the browser to another host, so there is no telemetry and no external base
map, and it prepares the query task at the start. Without that, Superset fails one of two queries
that arrive together right after a start, with `'NoneType' object has no attribute 'push'`.

Until the proxy exists, cookies also travel over plain HTTP, forwarded headers are ignored, and each
of the two web processes counts login attempts by itself.

## Verification

No regular test or gate starts Superset. `make test-superset` is its own test section, for a milestone
audit whose group changed the service and for a direct request. `make ci-task` names it after such a
change and does not run it. It creates one user for each role, checks the following and removes the users:

- the login page and the texts of both languages, before the login;
- no data for a visitor who is not signed in;
- "permission denied" from PostgreSQL for every schema of `kn` but `analytics`, as `Admin`. The list
  comes from the database, so a new schema is checked too. The raw archive is files, not a schema;
- refusal of ten statements that are no query or that change a limit;
- exactly 10,000 rows of a longer result;
- a slow query that PostgreSQL stops after 30 s;
- the difference between an analyst and an author.

These regular tests need no Superset: `tests/integration/test_roles.py` checks the login
`kn_analyst`, its limits and the private metadata database. `tests/deploy/` checks the pins, the
isolation of the service and the overlay catalog.
