"""The identity roles of the identifier design and the text form that each one writes."""

from typing import Final, Literal, get_args

from kn.keys.recipe import ARCHIVE_PREFIX, KN_ID_PREFIX
from kn.keys.registry import DIGEST_PATTERN, pattern

type Role = Literal[
    "content_key",
    "operation_key",
    "opaque_id",
    "archive_identity",
    "version_digest",
    "integrity_digest",
    "identity_digest",
    "hash_link",
    "event_identity",
    "logical_id",
    "native_id",
]
ROLES: Final[tuple[str, ...]] = get_args(Role.__value__)
# Keys of a registered kind. An archive identity may also accept kinds, as a fetch reference does.
KIND_ROLES: Final = frozenset({"content_key", "operation_key"})
DIGEST_ROLES: Final = frozenset(
    {"version_digest", "integrity_digest", "identity_digest", "hash_link", "event_identity"}
)
UUID_ROLES: Final = KIND_ROLES | {"opaque_id", "archive_identity"}
# Text that its owner writes: KN never derives, checks or converts it.
TEXT_ROLES: Final = frozenset({"logical_id", "native_id"})
# These name a record that some table, journal or archive holds.
REFERENCE_ROLES: Final = UUID_ROLES | {"hash_link", "event_identity"}

KEY_VERSION: Final = 8
OPAQUE_VERSION: Final = 7
ARCHIVE_VERSION: Final = 5


def _uuid(prefix: str, version: int) -> str:
    return (
        f"^{prefix}[0-9a-f]{{8}}-[0-9a-f]{{4}}-{version}[0-9a-f]{{3}}-[89ab][0-9a-f]{{3}}"
        "-[0-9a-f]{12}$"
    )


KN_ID_PATTERN: Final = _uuid(KN_ID_PREFIX, OPAQUE_VERSION)
ARCHIVE_ID_PATTERN: Final = _uuid(ARCHIVE_PREFIX, ARCHIVE_VERSION)


def text_patterns(role: str, kinds: tuple[str, ...] = ()) -> tuple[str, ...]:
    """One anchored pattern for each form the role accepts; none for text of another owner."""
    if role in TEXT_ROLES:
        return ()
    if role in DIGEST_ROLES:
        return (DIGEST_PATTERN,)
    fixed = {"opaque_id": (KN_ID_PATTERN,), "archive_identity": (ARCHIVE_ID_PATTERN,)}
    return fixed.get(role, ()) + tuple(pattern(kind) for kind in kinds)
