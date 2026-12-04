"""Read one Drive blob with scoped authentication and a verified, bounded download."""

import asyncio
import json
import re
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Annotated

import httpx
from google.auth.exceptions import GoogleAuthError
from google.oauth2.service_account import Credentials
from pydantic import BaseModel, ConfigDict, Field

from kn.archive.files import read_small, sync_file
from kn.archive.model import CHUNK_SIZE, ArchiveError, Digest
from kn.engine.http import network
from kn.engine.outcomes import RunFailure
from kn.engine.packages.files import ZIP_SUFFIX, PackageError
from kn.engine.packages.locations import DriveLocation

API = "https://www.googleapis.com/drive/v3/files"
TOKEN_URL = "https://oauth2.googleapis.com/token"
READ_ONLY = "https://www.googleapis.com/auth/drive.readonly"
_METADATA_FIELDS = "name,mimeType,size,sha256Checksum,headRevisionId"
_ZIP_TYPES = {"application/zip", "application/x-zip-compressed", "application/octet-stream"}
_JSON_LIMIT = 64 * 1024
_CONTROL_TIMEOUT = 30
_DOWNLOAD_TIMEOUT = 300
_BEARER = re.compile(r"[A-Za-z0-9._~+/-]+=*")


class DriveMetadata(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    size_text: Annotated[str, Field(alias="size", pattern=r"^[0-9]{1,19}$")]
    checksum: Digest = Field(alias="sha256Checksum")
    revision: Annotated[str, Field(alias="headRevisionId", min_length=1, max_length=512)]

    @property
    def size(self) -> int:
        return int(self.size_text)


@dataclass(frozen=True, slots=True)
class TokenResponse:
    status: int
    headers: dict[str, str]
    data: bytes = field(repr=False)


def access_token(path: Path | None) -> str:
    if path is None:
        raise PackageError("drive_credentials")
    try:
        info = json.loads(read_small(path, _JSON_LIMIT))
        if (
            not isinstance(info, dict)
            or info.get("type") != "service_account"
            or info.get("token_uri") != TOKEN_URL
            or info.get("universe_domain", "googleapis.com") != "googleapis.com"
        ):
            raise ValueError
        credential = Credentials.from_service_account_info(info, scopes=[READ_ONLY])
    except (ArchiveError, OSError, ValueError, GoogleAuthError, TypeError, KeyError):
        raise PackageError("drive_credentials") from None
    try:
        credential.refresh(_token_request)
    except (GoogleAuthError, ValueError, TypeError, KeyError):
        raise PackageError("drive_auth") from None
    token = credential.token
    if not isinstance(token, str) or not _BEARER.fullmatch(token):
        raise PackageError("drive_auth")
    return token


def _token_request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
    **kwargs: object,
) -> TokenResponse:
    if url != TOKEN_URL or method != "POST":
        raise PackageError("drive_auth")
    return TokenResponse(200, {}, asyncio.run(_exchange_token(body, headers or {})))


async def _exchange_token(body: bytes | None, headers: dict[str, str]) -> bytes:
    async with _request(
        httpx.URL(TOKEN_URL), headers, ssl.create_default_context(), method="POST", body=body
    ) as response:
        return await _bounded_response(response)


class Drive:
    def __init__(self, location: DriveLocation, credentials: Path | None) -> None:
        self.url = httpx.URL(f"{API}/{location.file_id}")
        self._headers = {"Authorization": "Bearer " + access_token(credentials)}
        self._trust = ssl.create_default_context()

    def metadata(self, limit: int) -> DriveMetadata:
        return asyncio.run(self._metadata(limit))

    async def _metadata(self, limit: int) -> DriveMetadata:
        url = self.url.copy_with(params={"fields": _METADATA_FIELDS, "supportsAllDrives": "true"})
        async with _request(url, self._headers, self._trust) as response:
            try:
                info = json.loads(await _bounded_response(response))
                if not isinstance(info, dict):
                    raise ValueError
                name, mime = info.get("name"), info.get("mimeType")
                if (
                    not isinstance(name, str)
                    or not name.lower().endswith(ZIP_SUFFIX)
                    or not isinstance(mime, str)
                    or mime not in _ZIP_TYPES
                ):
                    raise PackageError("drive_not_zip")
                metadata = DriveMetadata.model_validate(info)
            except PackageError:
                raise
            except ValueError:
                raise PackageError("drive_metadata") from None
        if metadata.size > limit:
            raise PackageError("archive_size")
        return metadata

    def download(self, destination: Path, metadata: DriveMetadata) -> None:
        asyncio.run(self._download(destination, metadata))

    async def _download(self, destination: Path, metadata: DriveMetadata) -> None:
        url = self.url.copy_with(params={"alt": "media", "supportsAllDrives": "true"})
        digest = sha256()
        size = 0
        with destination.open("xb") as stream:
            async with _request(
                url, self._headers, self._trust, timeout=_DOWNLOAD_TIMEOUT
            ) as response:
                async for chunk in response.aiter_raw(chunk_size=CHUNK_SIZE):
                    size += len(chunk)
                    if size > metadata.size:
                        raise PackageError("drive_size")
                    digest.update(chunk)
                    stream.write(chunk)
            if size != metadata.size:
                raise PackageError("drive_size")
            if digest.hexdigest() != metadata.checksum:
                raise PackageError("drive_checksum")
            sync_file(stream)


@asynccontextmanager
async def _request(
    url: httpx.URL,
    headers: dict[str, str],
    trust: ssl.SSLContext,
    *,
    method: str = "GET",
    body: bytes | None = None,
    timeout: int = _CONTROL_TIMEOUT,
) -> AsyncIterator[httpx.Response]:
    headers = {**headers, "Accept-Encoding": "identity"}
    try:
        async with asyncio.timeout(timeout):
            address = await network.address_for(url.host, 443)
            async with network.exchange(
                url, address, headers, trust=trust, method=method, content=body
            ) as response:
                if response.status_code != 200:
                    raise PackageError("drive_auth" if method == "POST" else "drive_http")
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise PackageError("drive_encoding")
                yield response
    except (TimeoutError, RunFailure, httpx.HTTPError):
        raise PackageError("drive_network") from None


async def _bounded_response(response: httpx.Response) -> bytes:
    body = bytearray()
    async for chunk in response.aiter_raw():
        if len(body) + len(chunk) > _JSON_LIMIT:
            raise PackageError("drive_response_size")
        body.extend(chunk)
    return bytes(body)
