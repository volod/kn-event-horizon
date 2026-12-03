"""Resolve owner-configured package locations without interpreting sharing URLs."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from kn.engine.packages.files import PackageError

_DRIVE_ID = re.compile(r"[A-Za-z0-9_-]{1,256}")
_URI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


@dataclass(frozen=True, slots=True)
class DriveLocation:
    file_id: str

    def __post_init__(self) -> None:
        if not _DRIVE_ID.fullmatch(self.file_id):
            raise PackageError("package_location")


type PackageLocation = Path | DriveLocation


def configured_value(variable: str, project_root: Path) -> str | None:
    value = os.environ.get(variable)
    if value is not None:
        return value or None
    return dotenv_values(project_root / ".env", interpolate=False).get(variable) or None


def resolve_location(value: str | None, default: Path, project_root: Path) -> PackageLocation:
    if not value:
        return default
    if value.startswith("gdrive:"):
        return DriveLocation(value.removeprefix("gdrive:"))
    if _URI_SCHEME.match(value) or "\x00" in value:
        raise PackageError("package_location")
    path = Path(value)
    return path if path.is_absolute() else project_root / path
