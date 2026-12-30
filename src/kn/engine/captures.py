"""Commit every HTTP response before parsing and replay its original wire bytes."""

import os
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from io import BytesIO
from re import compile as regex
from urllib.parse import quote, quote_plus

from kn.archive import Archive
from kn.archive.inputs import capture_credentials
from kn.archive.model import (
    MAX_CAPTURES,
    ArchiveError,
    BatchKey,
    Capture,
    Redaction,
    Retention,
    deletion_scope,
)
from kn.engine.archived import (
    CAPTURE_KEY,
    ArchivedPages,
    Counter,
    capture_ids,
    decode,
    page_key,
    read_pages,
)
from kn.engine.http.client import Response
from kn.engine.http.policy import Validators
from kn.engine.http.session import Session
from kn.engine.http.usage import RequestUsage
from kn.engine.outcomes import RunFailure
from kn.engine.profile import SnapshotProfile

SNAPSHOT_BATCH = "snapshot"
_INTERNAL = "internal"
_ETAG = regex(r'^(?:W/)?"[!#-~]*"$')


@dataclass(slots=True)
class _Acquisition:
    profile: SnapshotProfile
    code_digest: str
    usage: RequestUsage
    redaction: Redaction
    key: BatchKey
    count: Counter | None
    failure: list[RunFailure] = field(default_factory=list)


def _captures(acquisition: _Acquisition, validators: Validators | None) -> Iterator[Capture]:
    """Fetch the first page, then each next page, until the listing ends or a page fails.

    A failure after the first page ends the listing; the pages before it are still committed.
    """
    profile, pagination = acquisition.profile, acquisition.profile.pagination
    if acquisition.usage.sampling is not None:
        acquisition.usage.sampling.check()
    redaction = acquisition.redaction
    credential = redaction.secret_values[0] if redaction.secret_values else None
    target = None if pagination is None else pagination.first(profile.endpoint)
    session = Session(
        profile.http,
        profile.endpoint,
        acquisition.usage,
        credential,
        validators,
        sampling=profile.sampling,
    )
    with closing(session):
        seen: set[str] = set()
        for number in range(1, MAX_CAPTURES + 1):
            try:
                response = session.fetch(target)
                body = _page_body(profile, response)
            except RunFailure as error:
                if number == 1:
                    raise
                acquisition.failure.append(error)
                return
            key = CAPTURE_KEY if pagination is None else page_key(number)
            yield _capture(acquisition, response, key)
            target = _following(acquisition, response, body, number, seen)
            if target is None:
                return
        acquisition.failure.append(RunFailure("budget_exhausted"))


def _page_body(profile: SnapshotProfile, response: Response) -> bytes | None:
    # Validate wire encoding before yielding a page to the atomic archive batch.
    if profile.pagination is None or response.exchange.status != 200:
        return None
    return decode(
        response.body, response.exchange.response_headers, profile.http.limits.max_decoded_bytes
    )


def _following(
    acquisition: _Acquisition, response: Response, body: bytes | None, number: int, seen: set[str]
) -> str | None:
    """The next page URL; a failure to derive it ends the listing with that failure."""
    profile, pagination = acquisition.profile, acquisition.profile.pagination
    if pagination is None or body is None:
        return None
    seen.add(str(response.url))
    try:
        target = pagination.next(
            profile.http,
            profile.endpoint,
            str(response.url),
            number,
            body,
            acquisition.count or (lambda _: 0),
        )
    except RunFailure as error:
        acquisition.failure.append(error)
        return None
    if target in seen:
        acquisition.failure.append(RunFailure("integrity_lost"))
        return None
    return target


def _capture(acquisition: _Acquisition, response: Response, key: str) -> Capture:
    profile = acquisition.profile
    fetched_at = datetime.now(UTC)
    capture = Capture(
        key=key,
        origin_uri=str(response.url),
        fetched_at=fetched_at,
        body=BytesIO(response.body),
        config_sha256=profile.config_digest,
        code_sha256=acquisition.code_digest,
        retention=Retention(
            access=_INTERNAL,
            deletion_scope=deletion_scope(profile.stream.source_id),
            expires_at=fetched_at + timedelta(days=profile.retention_days),
        ),
        http=response.exchange,
    )
    if response.body:
        _check_payload(profile, capture, response, acquisition.redaction)
    return capture


def _check_payload(
    profile: SnapshotProfile, capture: Capture, response: Response, redaction: Redaction
) -> None:
    secrets = capture_credentials(capture, redaction)
    if not secrets:
        return
    headers = response.exchange.response_headers
    expanded = decode(response.body, headers, profile.http.limits.max_decoded_bytes)
    for secret in secrets:
        variants = {secret, quote(secret, safe=""), quote_plus(secret), secret.replace("/", r"\/")}
        if any(value.encode("utf-8") in expanded for value in variants):
            raise RunFailure("payload_invalid", "blocked")


def _validators(
    archive: Archive, profile: SnapshotProfile, code_digest: str, prior: BatchKey | None
) -> Validators | None:
    policy = profile.http
    if prior is None or not (policy.etag or policy.last_modified):
        return None
    try:
        metadata = archive.metadata(capture_ids(archive, profile, prior)[0])
    except ArchiveError as error:
        if error.code == "capture_tombstoned":
            return None
        raise
    if (
        metadata.config_sha256 != profile.config_digest
        or metadata.code_sha256 != code_digest
        or metadata.http is None
        or metadata.status != 200
    ):
        return None
    headers = dict(metadata.http.response_headers)
    if headers.get("vary", "").strip() == "*":
        return None
    etag = headers.get("etag", "")
    return Validators(
        metadata.origin_uri,
        etag if policy.etag and _ETAG.fullmatch(etag) else None,
        headers.get("last-modified") if policy.last_modified else None,
    )


def archived_snapshot(
    archive: Archive,
    profile: SnapshotProfile,
    key: BatchKey,
    code_digest: str,
    usage: RequestUsage | None,
    prior: BatchKey | None = None,
    count: Counter | None = None,
) -> ArchivedPages:
    try:
        failure = None
        if usage is not None:
            credential = os.environ.get(profile.http.auth_env or "")
            redaction = Redaction(
                query_parameters=profile.http.secret_query_parameters,
                secret_values=(credential,) if credential else (),
            )
            acquisition = _Acquisition(profile, code_digest, usage, redaction, key, count)
            # A committed batch wins over an interrupted attempt. Its iterator is never consumed.
            _commit(archive, acquisition, prior)
            failure = next(iter(acquisition.failure), None)
        return read_pages(archive, profile, key, code_digest, count, failure)
    except (ArchiveError, OSError):
        raise RunFailure("integrity_lost") from None


def _commit(archive: Archive, acquisition: _Acquisition, prior: BatchKey | None) -> None:
    profile = acquisition.profile
    validators = _validators(archive, profile, acquisition.code_digest, prior)
    try:
        archive.commit(
            acquisition.key,
            _captures(acquisition, validators),
            limits=profile.http.limits,
            redaction=acquisition.redaction,
        )
    except ArchiveError as error:
        if error.code in {"decoded_size", "payload_size"}:
            raise RunFailure("budget_exhausted") from None
        if error.code in {"content_encoding", "invalid_content_encoding", "http_headers"}:
            raise RunFailure("payload_invalid") from None
        raise
