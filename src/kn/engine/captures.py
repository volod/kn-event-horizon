"""Commit the final HTTP response before parsing and replay its original wire bytes."""

import asyncio
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from re import compile as regex
from typing import BinaryIO
from urllib.parse import quote, quote_plus

from kn.archive import Archive
from kn.archive.files import decoded_size
from kn.archive.inputs import capture_credentials, content_encoding
from kn.archive.model import (
    ArchiveError,
    BatchKey,
    Capture,
    Headers,
    Metadata,
    Redaction,
    Retention,
)
from kn.engine.http.client import fetch
from kn.engine.http.policy import Validators
from kn.engine.http.retry import response_failure
from kn.engine.http.usage import RequestUsage
from kn.engine.outcomes import RunFailure
from kn.engine.profile import SnapshotProfile

SNAPSHOT_BATCH = "snapshot"
CAPTURE_KEY = "response"
_INTERNAL = "internal"
_CONDITIONAL = frozenset({"if-none-match", "if-modified-since"})
_ETAG = regex(r'^(?:W/)?"[!#-~]*"$')


def _capture(
    profile: SnapshotProfile,
    code_digest: str,
    usage: RequestUsage,
    redaction: Redaction,
    prior: BatchKey | None,
    archive: Archive,
) -> Iterator[Capture]:
    if usage.sampling is not None:
        usage.sampling.check()
    credential = redaction.secret_values[0] if redaction.secret_values else None
    validators = _validators(archive, profile, code_digest, prior)
    response = asyncio.run(
        fetch(
            profile.http, profile.endpoint, usage, credential, validators, sampling=profile.sampling
        )
    )
    fetched_at = datetime.now(UTC)
    capture = Capture(
        key=CAPTURE_KEY,
        origin_uri=str(response.url),
        fetched_at=fetched_at,
        body=BytesIO(response.body),
        config_sha256=profile.config_digest,
        code_sha256=code_digest,
        retention=Retention(
            access=_INTERNAL,
            deletion_scope=profile.stream.source_id.replace(":", "."),
            expires_at=fetched_at + timedelta(days=profile.retention_days),
        ),
        http=response.exchange,
    )
    if response.body:
        _check_payload(profile, capture, response.exchange.response_headers, redaction)
    yield capture


def _check_payload(
    profile: SnapshotProfile, capture: Capture, headers: Headers, redaction: Redaction
) -> None:
    secrets = capture_credentials(capture, redaction)
    if not secrets:
        return
    expanded = _decode(capture.body, headers, profile.http.limits.max_decoded_bytes)
    for secret in secrets:
        variants = {secret, quote(secret, safe=""), quote_plus(secret), secret.replace("/", r"\/")}
        if any(value.encode("utf-8") in expanded for value in variants):
            raise RunFailure("payload_invalid", "blocked")


def _decode(stream: BinaryIO, headers: Headers, limit: int) -> bytes:
    with BytesIO() as expanded:
        try:
            decoded_size(stream, content_encoding(headers), limit, expanded)
        except ArchiveError as error:
            if error.code == "decoded_size":
                raise RunFailure("budget_exhausted") from None
            raise RunFailure("payload_invalid") from None
        return expanded.getvalue()


def _capture_id(archive: Archive, key: BatchKey) -> str:
    manifest = archive.batch(key)
    if len(manifest.captures) != 1 or manifest.captures[0].key != CAPTURE_KEY:
        raise RunFailure("integrity_lost")
    return manifest.captures[0].record_id


def _validators(
    archive: Archive, profile: SnapshotProfile, code_digest: str, prior: BatchKey | None
) -> Validators | None:
    policy = profile.http
    if prior is None or not (policy.etag or policy.last_modified):
        return None
    metadata = archive.metadata(_capture_id(archive, prior))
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
) -> tuple[Metadata, bytes]:
    try:
        if usage is not None:
            credential = os.environ.get(profile.http.auth_env or "")
            redaction = Redaction(
                query_parameters=profile.http.secret_query_parameters,
                secret_values=(credential,) if credential else (),
            )
            # A committed batch wins over an interrupted attempt. Its iterator is never consumed.
            _commit(archive, profile, key, code_digest, usage, redaction, prior)
        identifier = _capture_id(archive, key)
        with BytesIO() as payload:
            metadata = archive.replay(identifier, payload)
            headers = _validate_response(profile, key, code_digest, metadata)
            if metadata.status == 304:
                return metadata, b""
            return metadata, _decode(payload, headers, profile.http.limits.max_decoded_bytes)
    except (ArchiveError, OSError):
        raise RunFailure("integrity_lost") from None


def _commit(
    archive: Archive,
    profile: SnapshotProfile,
    key: BatchKey,
    code_digest: str,
    usage: RequestUsage,
    redaction: Redaction,
    prior: BatchKey | None,
) -> None:
    try:
        archive.commit(
            key,
            _capture(profile, code_digest, usage, redaction, prior, archive),
            limits=profile.http.limits,
            redaction=redaction,
        )
    except ArchiveError as error:
        if error.code in {"decoded_size", "payload_size"}:
            raise RunFailure("budget_exhausted") from None
        if error.code in {"content_encoding", "invalid_content_encoding", "http_headers"}:
            raise RunFailure("payload_invalid") from None
        raise


def _validate_response(
    profile: SnapshotProfile, key: BatchKey, code_digest: str, metadata: Metadata
) -> Headers:
    if (
        metadata.batch != key
        or metadata.config_sha256 != profile.config_digest
        or metadata.code_sha256 != code_digest
        or metadata.kind != "response"
        or metadata.http is None
    ):
        raise RunFailure("integrity_lost")
    if metadata.status == 304:
        if metadata.payload_size or _CONDITIONAL.isdisjoint(
            name for name, _ in metadata.http.request_headers
        ):
            raise RunFailure("payload_invalid")
        return ()
    if metadata.status != 200:
        raise response_failure(metadata.status or 0)
    mime_type = (metadata.mime_type or "").partition(";")[0].strip().lower()
    if (
        mime_type not in profile.http.content_types
        or sum(name == "content-type" for name, _ in metadata.http.response_headers) != 1
    ):
        raise RunFailure("payload_invalid")
    return metadata.http.response_headers
