"""Constants for loading an interchange package as evidence."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

PACKAGE_SOURCE_ID = "interchange:package"
PACKAGE_DOMAIN = "interchange"
PACKAGE_BATCH = "interchange"
PACKAGE_MIME = "application/zip"
PACKAGE_KEY = "package"
PACKAGE_CODE = hashlib.sha256(b"kn.interchange.import 0.1.0\n").hexdigest()
# The import rule that a capture names in the archive, so that its replay repeats the import. Evidence
# keeps PACKAGE_CODE, because its key must not change with the rule.
# - PACKAGE_CODE: left out an empty observation field, and the validity of every field.
# - WAITING_CODE: journals an empty observation field as waiting, and left out the validity.
# - VALIDITY_CODE: also reads the validity, but still archived before checking the load.
# - CAPTURE_CODE: checks the whole load before archiving.
WAITING_CODE = hashlib.sha256(b"kn.interchange.import 0.1.0 waiting\n").hexdigest()
VALIDITY_CODE = hashlib.sha256(b"kn.interchange.import 0.1.0 waiting validity\n").hexdigest()
CAPTURE_CODE = hashlib.sha256(b"kn.interchange.import 0.1.0 waiting validity checked\n").hexdigest()
UNCHECKED_CODES = frozenset({PACKAGE_CODE, WAITING_CODE, VALIDITY_CODE})
DELETION_SCOPE = "interchange.package"
FORBIDDEN = "forbidden"
OWNER_PRIVATE = "owner_private"
ACTOR = "engine:ingestion"
# Identity observations use one clock so a later package with the same keys resumes.
IDENTITY_AT = datetime(2020, 1, 1, tzinfo=UTC)


def reads_validity(code_sha256: str) -> bool:
    """Whether an import under this rule gave its claims the validity that the package states."""
    return code_sha256 not in {PACKAGE_CODE, WAITING_CODE}


@dataclass(frozen=True)
class OpenedPackage:
    """A package upgraded to the loaded contract, with extension field ids removed."""

    manifest: dict[str, Any]
    records: tuple[dict[str, Any], ...]
    extensions: tuple[str, ...]
