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
# The import rule that a capture names in the archive. Captures of the earlier rule name PACKAGE_CODE:
# they left out an empty observation field instead of journaling it as waiting. Evidence keeps
# PACKAGE_CODE, because the reading of a stated field did not change.
CAPTURE_CODE = hashlib.sha256(b"kn.interchange.import 0.1.0 waiting\n").hexdigest()
DELETION_SCOPE = "interchange.package"
FORBIDDEN = "forbidden"
OWNER_PRIVATE = "owner_private"
ACTOR = "engine:ingestion"
# Identity observations use one clock so a later package with the same keys resumes.
IDENTITY_AT = datetime(2020, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class OpenedPackage:
    """A package upgraded to the loaded contract, with extension field ids removed."""

    manifest: dict[str, Any]
    records: tuple[dict[str, Any], ...]
    extensions: tuple[str, ...]
