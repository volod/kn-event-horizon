"""Shape checks for one ledger row. Cross-row rules live in `validate`."""

import json
import re
from datetime import datetime

from kn_ontology.keys import text_digest

from kn.contracts.diagnostics import ContractError, Location
from kn.contracts.model import canonical
from kn.instants import utc
from kn.interchange.ledger.model import (
    ACTIONS,
    APPROVAL_DECISIONS,
    BINDING_STATUSES,
    CONFLICT_KINDS,
    LOSS_KINDS,
    OBJECT_CONFLICTS,
    OBJECT_FIELD,
    OWNERS,
    PLAN_STATUSES,
    RECEIPT_OUTCOMES,
    REDIRECT_STATES,
    RIGHTS,
    SYNC_STATES,
    VERIFICATION_ATTRIBUTIONS,
    VERIFICATION_PURPOSES,
    Provenance,
    ValueHash,
    Verification,
)
from kn.interchange.values import origin_problems
from kn.keys.forms import KN_ID_PATTERN, KeyFormError
from kn.keys.registry import DIGEST_TEXT
from kn.keys.typed import CITED_FORM

_VERSION = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_COUNTERPART = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
_TOKEN = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_KN = re.compile(KN_ID_PATTERN)
_CREDENTIALS = frozenset({"authorization", "password", "secret", "token"})


def problem(path: Location, rule: str, hint: str) -> ContractError:
    return ContractError(path, rule, hint)


def complete(value: str, path: Location) -> list[ContractError]:
    """Refuse a blank, padded, or broken key without repeating it."""
    if not value or value.strip() != value or any(char in value for char in "\x00\n\r"):
        return [problem(path, "key", "use a complete key")]
    return []


def counterpart(value: str, path: Location) -> list[ContractError]:
    found = complete(value, path)
    if not found and _COUNTERPART.fullmatch(value) is None:
        found.append(problem(path, "key", "use a synthetic counterpart id"))
    return found


def counterpart_resource(value: str, path: Location) -> list[ContractError]:
    """A counterpart's own resource name. An interchange class ID has a dot and is refused."""
    return token(value, path, "name a counterpart resource")


def version(value: str, path: Location) -> list[ContractError]:
    found = complete(value, path)
    if not found and _VERSION.fullmatch(value) is None:
        found.append(problem(path, "key", "record the comparison version"))
    return found


def kn_id(value: str, path: Location) -> list[ContractError]:
    if _KN.fullmatch(value) is None:
        return [problem(path, "reference", "use a canonical kn: UUIDv7")]
    return []


def subject_id(value: str | None, path: Location) -> list[ContractError]:
    """A subject KN ID, or null when the row cites a parameter template."""
    return [] if value is None else kn_id(value, path)


def cited(value: str, path: Location) -> list[ContractError]:
    """The key of a claim or of its stand-in. A SHA-256 key has no kind and is refused."""
    try:
        CITED_FORM.check(value)
    except KeyFormError as error:
        return [problem(path, error.code, error.hint)]
    return []


def digest(value: str, path: Location) -> list[ContractError]:
    if DIGEST_TEXT.fullmatch(value) is None:
        return [problem(path, "hash", "use a SHA-256 hex digest")]
    return []


def member(value: str, allowed: tuple[str, ...], path: Location, hint: str) -> list[ContractError]:
    if value not in allowed:
        return [problem(path, "enum", hint)]
    return []


def instant(value: datetime, path: Location) -> list[ContractError]:
    try:
        utc(value)
    except ValueError:
        return [problem(path, "provenance", "use a UTC timestamp with an explicit offset")]
    return []


def provenance(item: Provenance, path: Location) -> list[ContractError]:
    found = cited(item.claim_key, (*path, "claim_key"))
    found.extend(origin_problems(item.origin_uri, (*path, "origin_uri")))
    found.extend(instant(item.fetched_at, (*path, "fetched_at")))
    if _TOKEN.fullmatch(item.licence) is None:
        found.append(problem((*path, "licence"), "provenance", "use a licence token"))
    found.extend(version(item.record_version, (*path, "record_version")))
    return found


def hashed(item: ValueHash, path: Location) -> list[ContractError]:
    found = version(item.version, (*path, "version"))
    found.extend(digest(item.digest, (*path, "hash")))
    found.extend(_canonical(item.value, item.digest, path))
    return found


def verification(item: Verification | None, path: Location) -> list[ContractError]:
    if item is None:
        return []
    found = digest(item.ref, (*path, "ref"))
    found.extend(
        member(item.purpose, VERIFICATION_PURPOSES, (*path, "purpose"), "use a review purpose")
    )
    found.extend(
        member(
            item.attribution,
            VERIFICATION_ATTRIBUTIONS,
            (*path, "attribution"),
            "use local or external attribution",
        )
    )
    return found


def detail(text: str, path: Location) -> list[ContractError]:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return [problem(path, "detail", "store a canonical JSON object")]
    if not isinstance(parsed, dict) or canonical(parsed) != text:
        return [problem(path, "detail", "store a canonical JSON object")]
    if any(str(key).lower() in _CREDENTIALS for key in parsed):
        return [problem(path, "detail", "omit credentials from conflict detail")]
    return []


def binding_shape(
    status: str,
    redirect_state: str,
    redirect_kn_id: str | None,
    kn: str,
    ended: datetime | None,
    path: Location,
) -> list[ContractError]:
    """Align status, redirect and ended_at. The active unique index uses ended_at."""
    found = member(status, BINDING_STATUSES, (*path, "status"), "use a binding status")
    found.extend(
        member(redirect_state, REDIRECT_STATES, (*path, "redirect_state"), "use a redirect state")
    )
    if (status == "active") != (ended is None):
        found.append(problem(path, "binding", "close a binding by recording ended_at"))
    found.extend(_redirect(status, redirect_state, redirect_kn_id, kn, path))
    return found


def _redirect(
    status: str,
    redirect_state: str,
    redirect_kn_id: str | None,
    kn: str,
    path: Location,
) -> list[ContractError]:
    if redirect_state == "redirect":
        return _redirect_target(status, redirect_kn_id, kn, path)
    if redirect_kn_id is not None or status == "redirected":
        return [
            problem((*path, "redirect_state"), "binding", "omit a redirect unless it redirects")
        ]
    return []


def _redirect_target(
    status: str, redirect_kn_id: str | None, kn: str, path: Location
) -> list[ContractError]:
    found: list[ContractError] = []
    if redirect_kn_id is None or redirect_kn_id == kn:
        found.append(
            problem((*path, "redirect_kn_id"), "binding", "name a different redirect target")
        )
    elif _KN.fullmatch(redirect_kn_id) is None:
        found.append(problem((*path, "redirect_kn_id"), "reference", "use a canonical kn: UUIDv7"))
    if status != "redirected":
        found.append(problem((*path, "status"), "binding", "mark a redirect as redirected"))
    return found


def _canonical(text: str, digest_value: str, path: Location) -> list[ContractError]:
    if DIGEST_TEXT.fullmatch(digest_value) is None:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return [problem(path, "hash", "match the hash to the canonical value")]
    if canonical(parsed) != text or text_digest(text) != digest_value:
        return [problem(path, "hash", "match the hash to the canonical value")]
    return []


def loss(kind: str | None, path: Location) -> list[ContractError]:
    if kind is None:
        return []
    return member(kind, LOSS_KINDS, path, "use a loss kind")


def owner(value: str, path: Location) -> list[ContractError]:
    return member(value, OWNERS, path, "use kn or counterpart as the owner")


def rights(value: str, path: Location) -> list[ContractError]:
    return member(value, RIGHTS, path, "use a rights profile")


def sync_state(value: str, path: Location) -> list[ContractError]:
    return member(value, SYNC_STATES, path, "use a sync state")


def action(value: str, path: Location) -> list[ContractError]:
    return member(value, ACTIONS, path, "use create or update")


def plan_status(value: str, path: Location) -> list[ContractError]:
    return member(value, PLAN_STATUSES, path, "use a plan status")


def decision(value: str, path: Location) -> list[ContractError]:
    return member(value, APPROVAL_DECISIONS, path, "use an approval decision")


def outcome(value: str, path: Location) -> list[ContractError]:
    return member(value, RECEIPT_OUTCOMES, path, "use a receipt outcome")


def conflict_kind(value: str, path: Location) -> list[ContractError]:
    return member(value, CONFLICT_KINDS, path, "use a conflict kind")


def object_field(kind: str, field_id: str, path: Location) -> list[ContractError]:
    if field_id == OBJECT_FIELD:
        if kind not in OBJECT_CONFLICTS:
            return [problem(path, "reference", "reserve binding for a whole-binding conflict")]
        return []
    return complete(field_id, path)


def token(value: str, path: Location, hint: str) -> list[ContractError]:
    if _TOKEN.fullmatch(value) is None:
        return [problem(path, "key", hint)]
    return []
