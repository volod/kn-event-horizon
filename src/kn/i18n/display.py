"""Display forms of values that an operator only compares by eye.

Stored values, JSON output and values an operator types back as input keep their full form;
no command resolves a displayed abbreviation.
"""

import re

# A Git-style prefix: four characters are unique for the current contracts, but two already
# share three, so twelve leaves margin for growth.
DISPLAY_DIGEST_LENGTH = 12
_FULL_DIGEST = re.compile(r"[0-9a-f]{64}")


def display_digest(digest: object) -> str:
    """The first 12 characters of a full lowercase SHA-256 digest, for human lines only."""
    if not isinstance(digest, str) or _FULL_DIGEST.fullmatch(digest) is None:
        raise ValueError("display_digest needs a full lowercase SHA-256 digest")
    return digest[:DISPLAY_DIGEST_LENGTH]


def with_display_digest(result: dict[str, object], field: str) -> dict[str, object]:
    """A copy of a result with one digest field abbreviated; `--json` serializes the original."""
    return {**result, field: display_digest(result[field])}
