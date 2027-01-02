"""Superset settings of KN. They are part of the image, so a change needs make superset-up.

Limits: the database role kn_analyst caps time, temporary space and sessions (src/kn/db/analyst.py).
PostgreSQL has no row limit for a role, so SQL_MAX_ROW here caps the rows of every query, and no
user can raise it in the interface.
"""

import json
from pathlib import Path
from typing import Any

import sqlglot
from sqlalchemy.engine import URL
from sqlglot import exp
from superset.config import DISALLOWED_SQL_FUNCTIONS as _FUNCTIONS
from superset.exceptions import SupersetDMLNotAllowedException

_SECRETS = Path("/run/secrets")
_HOST, _PORT = "postgres", 5432
ANALYST = "kn_analyst"
ANALYTICS_URI = f"postgresql+psycopg2://{ANALYST}@{_HOST}:{_PORT}/kn"


def _secret(name: str) -> str:
    value = (_SECRETS / name).read_text(encoding="utf-8").strip()
    if not value:
        raise ValueError(f"secret {name} is empty")
    return value


SECRET_KEY = _secret("superset_secret_key")
SQLALCHEMY_DATABASE_URI = URL.create(
    "postgresql+psycopg2",
    username="superset",
    password=_secret("superset_password"),
    host=_HOST,
    port=_PORT,
    database="superset",
).render_as_string(hide_password=False)


def _stored_password(url: URL) -> str | None:
    """Keep the analyst password in its secret file, not in the metadata database."""
    known = (url.username, url.host) == (ANALYST, _HOST)
    return _secret("analyst_password") if known else None


SQLALCHEMY_CUSTOM_PASSWORD_STORE = _stored_password

# Interface languages. The bundled catalog has no Ukrainian flag code.
BABEL_DEFAULT_LOCALE = "en"
LANGUAGES = {
    "en": {"flag": "us", "name": "English"},
    "uk": {"flag": "ua", "name": "Ukrainian"},
}

# Superset has one format of numbers and dates for all languages, so each page gets that of its own.
_UKRAINIAN = json.loads((Path(__file__).parent / "uk_formats.json").read_text(encoding="utf-8"))


def COMMON_BOOTSTRAP_OVERRIDES_FUNC(data: dict[str, Any]) -> dict[str, Any]:
    return _UKRAINIAN if data.get("locale") == "uk" else {}


# Row limits of SQL Lab, charts, tables with server pagination and CSV exports.
SQL_MAX_ROW = 10_000
ROW_LIMIT = 10_000
TABLE_VIZ_MAX_ROW_SERVER = 10_000
DEFAULT_SQLLAB_LIMIT = 1_000
# Above the 30 s of the role, so that the database ends a slow query and frees its work.
SQLLAB_TIMEOUT = 45
SUPERSET_WEBSERVER_TIMEOUT = 60

# A session may change its own time limit, so no query may contain SET or set_config.
DISALLOWED_SQL_FUNCTIONS = {
    **_FUNCTIONS,
    "postgresql": _FUNCTIONS["postgresql"] | {"set_config"},
}


def SQL_QUERY_MUTATOR(sql: str, **_: Any) -> str:
    """Pass queries on unchanged and refuse every other statement, also SET, which Superset allows."""
    if not all(isinstance(item, exp.Query) for item in sqlglot.parse(sql, dialect="postgres")):
        raise SupersetDMLNotAllowedException()
    return sql


def FLASK_APP_MUTATOR(_: Any) -> None:
    """Prepare the query task at the start. Superset does it at the first query, and a second query at
    the same moment then fails with "'NoneType' object has no attribute 'push'"."""
    from superset.extensions import celery_app

    celery_app.finalize(auto=True)


# Nobody can register, and an anonymous visitor has no rights.
AUTH_USER_REGISTRATION = False
PUBLIC_ROLE_LIKE = None
PREVENT_UNSAFE_DB_CONNECTIONS = True

# The browser loads nothing from another host: no telemetry and no external base map.
TALISMAN_CONFIG = {
    "content_security_policy": {
        "base-uri": ["'self'"],
        "default-src": ["'self'"],
        "img-src": ["'self'", "blob:", "data:"],
        "worker-src": ["'self'", "blob:"],
        "connect-src": ["'self'"],
        "object-src": "'none'",
        "style-src": ["'self'", "'unsafe-inline'"],
        "font-src": ["'self'", "data:"],
        "script-src": ["'self'", "'strict-dynamic'"],
    },
    "content_security_policy_nonce_in": ["script-src"],
    "force_https": False,
    "session_cookie_secure": False,
}
