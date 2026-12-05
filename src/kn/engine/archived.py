"""Read a committed snapshot batch back page by page, as acquisition and replay both do.

A paginated batch is complete when its last retained page names no next page. Otherwise the
listing stopped early: its readable pages still load, and the run stays partial without moving
the checkpoint.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO

from kn.archive import Archive
from kn.archive.files import decoded_size
from kn.archive.inputs import content_encoding
from kn.archive.model import ArchiveError, BatchKey, Entry, Headers, Metadata
from kn.engine.batch import Page
from kn.engine.http.retry import response_failure
from kn.engine.outcomes import RunFailure
from kn.engine.profile import SnapshotProfile
from kn.review.model import digest

CAPTURE_KEY = "response"
PAGE_PREFIX = "page-"
_CONDITIONAL = frozenset({"if-none-match", "if-modified-since"})

type Counter = Callable[[bytes], int]


@dataclass(frozen=True, slots=True)
class ArchivedPages:
    pages: tuple[Page, ...]
    paged: bool
    # Why a paged listing ended before its last page, if it did.
    failure: RunFailure | None = None
    snapshot_token: str | None = None

    @property
    def first(self) -> Metadata:
        """The first response carries the batch status and its configuration and code digests."""
        return self.pages[0].capture

    @property
    def token(self) -> str:
        """A single response keeps its payload digest; pages bind their ordered digests."""
        if self.snapshot_token is not None:
            return self.snapshot_token
        if not self.paged:
            return self.first.payload_sha256
        return digest([page.capture.payload_sha256 for page in self.pages])

    @property
    def fetched_at(self) -> datetime:
        return max(page.capture.fetched_at for page in self.pages)


def page_key(number: int) -> str:
    return f"{PAGE_PREFIX}{number:04d}"


def decode(body: bytes, headers: Headers, limit: int) -> bytes:
    with BytesIO() as expanded:
        try:
            decoded_size(BytesIO(body), content_encoding(headers), limit, expanded)
        except ArchiveError as error:
            if error.code == "decoded_size":
                raise RunFailure("budget_exhausted") from None
            raise RunFailure("payload_invalid") from None
        return expanded.getvalue()


def capture_ids(archive: Archive, profile: SnapshotProfile, key: BatchKey) -> tuple[str, ...]:
    return tuple(entry.record_id for entry in _entries(archive, profile, key))


def _entries(archive: Archive, profile: SnapshotProfile, key: BatchKey) -> list[Entry]:
    """Record IDs in page order; the batch layout must match the profile's pagination."""
    captures = sorted(archive.batch(key).captures, key=lambda entry: entry.key)
    keys = [entry.key for entry in captures]
    expected = (
        [page_key(number) for number in range(1, len(keys) + 1)]
        if profile.pagination is not None
        else [CAPTURE_KEY]
    )
    if keys != expected:
        raise RunFailure("integrity_lost")
    return captures


def read_pages(
    archive: Archive,
    profile: SnapshotProfile,
    key: BatchKey,
    code_digest: str,
    count: Counter | None = None,
    failure: RunFailure | None = None,
    *,
    restoring: bool = False,
) -> ArchivedPages:
    pages: list[Page] = []
    for entry in _entries(archive, profile, key):
        if restoring and archive.is_tombstoned(entry):
            failure = RunFailure("integrity_lost")
            continue
        try:
            pages.append(_read_page(archive, profile, key, code_digest, entry.record_id))
        except RunFailure as error:
            if not pages or error.code == "integrity_lost":
                raise
            failure = failure or error
            break
    if not pages:
        raise ArchiveError("capture_tombstoned")
    if failure is None and count is not None:
        failure = _unfinished(profile, pages[-1], len(pages), count)
    return ArchivedPages(tuple(pages), profile.pagination is not None, failure)


def _read_page(
    archive: Archive, profile: SnapshotProfile, key: BatchKey, code_digest: str, record_id: str
) -> Page:
    with BytesIO() as payload:
        metadata = archive.replay(record_id, payload)
        headers = _validate_response(profile, key, code_digest, metadata)
        if metadata.status == 304:
            return Page(metadata, b"")
        limit = profile.http.limits.max_decoded_bytes
        return Page(metadata, decode(payload.getvalue(), headers, limit))


def _unfinished(
    profile: SnapshotProfile, last: Page, number: int, count: Counter
) -> RunFailure | None:
    """Why a retained listing is incomplete: its last page still names a next page."""
    pagination = profile.pagination
    if pagination is None:
        return None
    try:
        following = pagination.next(
            profile.http, profile.endpoint, last.capture.origin_uri, number, last.payload, count
        )
    except RunFailure as error:
        return error
    return None if following is None else RunFailure("integrity_lost")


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
