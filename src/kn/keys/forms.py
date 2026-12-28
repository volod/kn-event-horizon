"""The identity roles of the identifier design and the text form that each one writes."""

import re
from dataclasses import dataclass
from functools import cache
from typing import Any, Final, Literal, get_args

from pydantic import GetCoreSchemaHandler, GetJsonSchemaHandler
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema, core_schema
from sqlalchemy.exc import DontWrapMixin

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


class KeyFormError(ValueError, DontWrapMixin):
    """A value without the text form of a key that its place accepts, such as a SHA-256 key.

    The message names the accepted forms and never repeats the value. SQLAlchemy passes it on
    unchanged when a statement binds such a value.
    """

    code: Final = "key.form"

    def __init__(self, form: "KeyForm") -> None:
        self.hint = f"use the text form of {form.expected}"
        super().__init__(f"{self.code}: {self.hint}")


@dataclass(frozen=True)
class KeyForm:
    """The text form that one role and its kinds accept; usable as a Pydantic annotation."""

    role: str
    kinds: tuple[str, ...] = ()

    @property
    def expected(self) -> str:
        fixed = {"opaque_id": ("a KN ID",), "archive_identity": ("an archive ID",)}
        if self.role in DIGEST_ROLES:
            return "a SHA-256 digest"
        return " or ".join((*fixed.get(self.role, ()), *(f"a {kind} key" for kind in self.kinds)))

    @property
    def patterns(self) -> tuple[str, ...]:
        return text_patterns(self.role, self.kinds)

    def accepts(self, value: str) -> bool:
        return _matcher(self).fullmatch(value) is not None

    def check(self, value: str) -> str:
        if not self.accepts(value):
            raise KeyFormError(self)
        return value

    def __get_pydantic_core_schema__(
        self, source: Any, handler: GetCoreSchemaHandler
    ) -> CoreSchema:
        return core_schema.no_info_after_validator_function(self.check, handler(source))

    def __get_pydantic_json_schema__(
        self, schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        forms = [{"type": "string", "pattern": pattern} for pattern in self.patterns]
        return forms[0] if len(forms) == 1 else {"anyOf": forms}


@cache
def _matcher(form: KeyForm) -> re.Pattern[str]:
    return re.compile("|".join(form.patterns))


def key_form_error(error: BaseException) -> KeyFormError | None:
    """The key form error behind `error`, which a journal reader or a model may have wrapped."""
    if isinstance(error, KeyFormError):
        return error
    details = getattr(error, "errors", None)
    if not callable(details):
        return None
    causes = (item.get("ctx", {}).get("error") for item in details())
    return next((item for item in causes if isinstance(item, KeyFormError)), None)
