"""Resolve owner-configured package locations without interpreting sharing URLs."""

import os
import re
from pathlib import Path

from dotenv import dotenv_values

from kn.engine.packages.files import PackageError
from kn.quality.project_root import discover_project_root

_URI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


def configured_value(variable: str, project_root: Path) -> str | None:
    value = os.environ.get(variable)
    if value is not None:
        return value or None
    return dotenv_values(project_root / ".env", interpolate=False).get(variable) or None


def resolve_location(value: str | None, default: Path, project_root: Path | None) -> Path:
    if not value:
        return default
    if _URI_SCHEME.match(value) or "\x00" in value:
        raise PackageError("package_location")
    path = Path(value)
    return path if path.is_absolute() else (project_root or discover_project_root()) / path
