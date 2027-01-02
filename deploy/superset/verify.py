"""Check the running Superset over HTTP: both languages, the roles and the limits of SQL Lab.

It signs in as one user of each role that it creates for the run and removes again. It prints one
line for each check and exits 1 when one fails. make test-superset runs it in the container.
"""

import json
import secrets
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any

import requests
from superset.app import create_app

URL = "http://127.0.0.1:8088"
# The server ends it after the 30 s of the role. Superset would end it after 45 s.
SLOW = "SELECT count(*) FROM pg_class a, pg_class b, pg_class c, pg_class d"
ROLE_SECONDS, SUPERSET_SECONDS = 30, 45


class Session:
    def __init__(self, username: str, password: str) -> None:
        self.http = requests.Session()
        body = {"username": username, "password": password, "provider": "db", "refresh": False}
        answer = self.http.post(f"{URL}/api/v1/security/login", json=body, timeout=30)
        answer.raise_for_status()
        self.http.headers["Authorization"] = f"Bearer {answer.json()['access_token']}"
        token = self.http.get(f"{URL}/api/v1/security/csrf_token/", timeout=30).json()["result"]
        self.http.headers.update({"X-CSRFToken": token, "Referer": URL})

    def sql(self, statement: str, limit: int = 100) -> tuple[list[dict[str, Any]] | None, str]:
        """The rows, or None and the error."""
        body = {
            "database_id": self.database(),
            "sql": statement,
            "schema": "analytics",
            "client_id": secrets.token_hex(5),
            "queryLimit": limit,
            "runAsync": False,
        }
        answer = self.http.post(f"{URL}/api/v1/sqllab/execute/", json=body, timeout=90)
        found = answer.json()
        return (found["data"], "") if answer.ok else (None, json.dumps(found))

    def database(self) -> int:
        query = "(filters:!((col:database_name,opr:eq,value:analytics)))"
        found = self.http.get(f"{URL}/api/v1/database/", params={"q": query}, timeout=30).json()
        return int(found["result"][0]["id"])

    def create_dashboard(self) -> int | None:
        """The ID of a new dashboard, which is deleted again, or None when it is refused."""
        answer = self.http.post(
            f"{URL}/api/v1/dashboard/", json={"dashboard_title": "kn-verify"}, timeout=30
        )
        if answer.status_code == 403:
            return None
        answer.raise_for_status()
        found = int(answer.json()["id"])
        self.http.delete(f"{URL}/api/v1/dashboard/{found}", timeout=30).raise_for_status()
        return found


@contextmanager
def users(*roles: str) -> Iterator[dict[str, Session]]:
    """A signed-in user for each role. The users are removed again, also after a failure."""
    from superset import db, security_manager

    names = {role: f"kn-verify-{secrets.token_hex(4)}" for role in roles}
    try:
        sessions = {}
        for role, name in names.items():
            password, group = secrets.token_hex(16), security_manager.find_role(role)
            security_manager.add_user(name, "KN", "Verify", f"{name}@localhost", group, password)
            sessions[role] = Session(name, password)
        yield sessions
    finally:
        db.session.rollback()
        for name in names.values():
            if user := security_manager.find_user(name):
                remove_user(user)


def remove_user(user: Any) -> None:
    """Delete a user of this run with the log rows and queries that refer to it."""
    from superset import db
    from superset.models.core import Log
    from superset.models.sql_lab import Query

    db.session.query(Log).filter_by(user_id=user.id).delete()
    db.session.query(Query).filter_by(user_id=user.id).delete()
    db.session.delete(user)
    db.session.commit()


def check_language(language: str) -> str:
    """The login page opens in the language, and the browser gets its texts before the login."""
    http = requests.Session()
    http.get(f"{URL}/lang/{language}", timeout=30, allow_redirects=False)
    page = http.get(f"{URL}/login/", timeout=30)
    page.raise_for_status()
    if f"&#34;locale&#34;: &#34;{language}&#34;" not in page.text:
        return "the login page has another language"
    if language == "en":
        # The texts in the code are English. The browser asks for no pack.
        return ""
    pack = http.get(f"{URL}/superset/language_pack/{language}/", timeout=30).json()
    texts = pack["locale_data"]["superset"]
    if texts[""]["lang"] != language:
        return "the browser gets another catalog"
    return "" if len(texts) > 1_000 else "the catalog is almost empty"


def check_anonymous() -> str:
    """Nobody reads anything but the interface texts without a login."""
    for path in ("dashboard/", "chart/", "dataset/", "database/", "security/users/"):
        answer = requests.get(f"{URL}/api/v1/{path}", timeout=30)
        if answer.status_code != 401 and answer.json().get("count", 0):
            return f"{path} is open"
    answer = requests.post(f"{URL}/api/v1/sqllab/execute/", json={"sql": "SELECT 1"}, timeout=30)
    return "SQL Lab is open" if answer.ok else ""


def check_schemas(session: Session) -> str:
    """The server refuses every schema but analytics, also the ones that a later task adds."""
    rows, error = session.sql("SELECT nspname FROM pg_catalog.pg_namespace WHERE nspname !~ '^pg_'")
    if rows is None:
        return error
    open_schemas = {"analytics", "public", "information_schema"}
    closed = sorted({row["nspname"] for row in rows} - open_schemas)
    if not {"evidence", "identity", "space"} <= set(closed):
        return f"unexpected schemas: {closed}"
    for schema in closed:
        _, error = session.sql(f"SELECT * FROM {schema}.anything")
        if f"permission denied for schema {schema}" not in error:
            return f"{schema}: {error or 'readable'}"
    return ""


def check_statements(session: Session) -> str:
    """Nothing but a query runs, so a session keeps the limits of its role."""
    for statement in (
        "CREATE TABLE analytics.t (id int)",
        "SET statement_timeout = 0",
        "SET statement_timeout = 0; SELECT 1 AS id",
        "RESET statement_timeout",
        "SELECT set_config('statement_timeout', '0', false)",
        "SELECT pg_catalog.set_config('statement_timeout', '0', false)",
        "SELECT \"set_config\"('statement_timeout', '0', false)",
        "BEGIN; SELECT 1 AS id",
        "COPY (SELECT 1) TO STDOUT",
        "SHOW statement_timeout",
    ):
        rows, _ = session.sql(statement)
        if rows is not None:
            return f"accepted: {statement}"
    rows, error = session.sql("WITH a AS (SELECT 1 AS id) SELECT id FROM a UNION ALL SELECT 2")
    return "" if rows == [{"id": 1}, {"id": 2}] else f"a plain query failed: {error}"


def check_rows(session: Session, most: int) -> str:
    rows, error = session.sql(f"SELECT generate_series(1, {most * 3}) AS id", 1_000_000)
    return "" if rows and len(rows) == most else f"{len(rows or ())} rows {error}"


def check_time(session: Session) -> str:
    started = time.monotonic()
    _, error = session.sql(SLOW)
    seconds = time.monotonic() - started
    stopped = "canceling statement due to statement timeout" in error
    in_time = ROLE_SECONDS - 1 <= seconds < SUPERSET_SECONDS
    return "" if stopped and in_time else f"{seconds:.0f} s, {error}"


def check_roles(sessions: dict[str, Session]) -> str:
    """Both roles query analytics only. An author makes dashboards and an analyst does not."""
    for role, session in sessions.items():
        rows, error = session.sql("SELECT 1 AS id")
        if rows != [{"id": 1}]:
            return f"{role} cannot query: {error}"
        if session.sql("SELECT * FROM evidence.claims")[0] is not None:
            return f"{role} reads evidence"
    if sessions["analyst_read"].create_dashboard() is not None:
        return "analyst_read created a dashboard"
    return "" if sessions["dashboard_author"].create_dashboard() else "an author is refused"


def main() -> int:
    app = create_app()
    with (
        app.app_context(),
        users("Admin", "analyst_read", "dashboard_author") as sessions,
        ThreadPoolExecutor() as pool,
    ):
        checks = {
            **{
                f"language {name}": pool.submit(check_language, name)
                for name in app.config["LANGUAGES"]
            },
            "anonymous visitor": pool.submit(check_anonymous),
            "closed schemas": pool.submit(check_schemas, sessions["Admin"]),
            "queries only": pool.submit(check_statements, sessions["dashboard_author"]),
            "row limit": pool.submit(check_rows, sessions["Admin"], app.config["SQL_MAX_ROW"]),
            "time limit of the role": pool.submit(check_time, sessions["analyst_read"]),
            "roles": pool.submit(check_roles, sessions),
        }
        results = {name: check.result() for name, check in checks.items()}
    for name, problem in results.items():
        sys.stdout.write(f"{'FAILED' if problem else 'ok'}: {name} {problem}".rstrip() + "\n")
    return 1 if any(results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
