"""Admission and per-row validation for curated observations."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import SplitResult, parse_qsl, urlsplit

from sqlalchemy import select
from sqlalchemy.engine import Connection

from kn.archive.inputs import is_secret_query_parameter
from kn.archive.model import Metadata
from kn.contracts.model import Contract
from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey
from kn.engine.mapping.model import NativeRecord, Problem
from kn.engine.mapping.rules import MappingRules, compile_mapping
from kn.engine.outcomes import RunFailure
from kn.engine.quality.rules import QualityRules
from kn.identity.tracking.delivery import Citation
from kn.instants import utc
from kn.keys.registry import in_key_range
from kn.review.model import digest
from kn.sources.catalogue import catalogue_table
from kn.sources.config.schema import CrawlerConfigError, valid_offset_timestamp, valid_web_uri

CURATED_FILE = "curated_file"
ATTACHMENT_FIELD = "capture_file"
_CURATOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}")
_MAX_URI_LENGTH = 8192


@dataclass(frozen=True, slots=True)
class CuratedProfile:
    stream: StreamKey
    config: dict[str, Any]
    config_digest: str
    entry_point: str
    schema_fingerprint: str
    mapping: MappingRules
    quality: QualityRules
    directory: str
    uri_field: str
    time_field: str
    curator_field: str
    cited_sources: dict[str, str]
    capture_hosts: frozenset[str]
    secret_names: frozenset[str]
    retention_days: int
    request_budget: int = 0

    @classmethod
    def compile(cls, config: dict[str, Any], contracts: tuple[Contract, ...]) -> "CuratedProfile":
        access = config["access"]
        if (
            access["method"] != CURATED_FILE
            or config["raw"]["format"] != "warc"
            or config["cursor"]["strategy"] != "snapshot_hash"
            or any(name in access for name in ("watches", "auth_env", "pagination"))
            or config["approval"]["state"] != "enabled"
        ):
            raise CrawlerConfigError(
                ("access",),
                "unsupportedProfile",
                "use enabled local curation with snapshot_hash and WARC",
            )
        curated = access["curated"]
        rules = compile_mapping(config["mapping"], contracts)
        return cls(
            stream=StreamKey(config["identity"]["source_id"], DEFAULT_SCOPE, LIVE_NAMESPACE),
            config=config,
            config_digest=digest(config),
            entry_point=config["parse"]["entry_point"],
            schema_fingerprint=config["parse"]["schema_fingerprint"],
            mapping=rules,
            quality=QualityRules.from_config(config["quality"], rules.number_fields()),
            directory=curated["directory"],
            uri_field=curated["uri_field"],
            time_field=curated["capture_time_field"],
            curator_field=curated["curator_field"],
            cited_sources=dict(curated.get("cited_sources", {})),
            capture_hosts=frozenset(curated.get("capture_hosts", ())),
            secret_names=frozenset(
                name.casefold() for name in access.get("secret_query_parameters", ())
            ),
            retention_days=config["raw"]["retention_days"],
        )

    def check_sources(self, connection: Connection) -> None:
        sources = set(self.cited_sources.values())
        column = catalogue_table().c.source_id
        known: set[str] = (
            set(connection.scalars(select(column).where(column.in_(sources)))) if sources else set()
        )
        if self.stream.source_id in sources or known != sources:
            raise CrawlerConfigError(
                ("access", "curated", "cited_sources"),
                "catalogueReference",
                "cite known catalogue sources distinct from the curation source",
            )

    def cite(self, row: NativeRecord, capture: Metadata) -> Citation | tuple[Problem, ...]:
        return self.validate_row(row, capture.fetched_at)

    def validate_row(
        self, row: NativeRecord, archived_at: datetime
    ) -> Citation | tuple[Problem, ...]:
        uri = row.fields.get(self.uri_field)
        timestamp = row.fields.get(self.time_field)
        curator = row.fields.get(self.curator_field)
        parsed = self._uri(uri)
        at = _capture_time(timestamp, archived_at)
        analyst = curator if isinstance(curator, str) and _CURATOR.fullmatch(curator) else None
        missing_or_invalid = tuple(
            Problem("citation_missing" if raw is None or raw == "" else "citation_invalid", field)
            for field, raw, value in (
                (self.uri_field, uri, parsed),
                (self.time_field, timestamp, at),
                (self.curator_field, curator, analyst),
            )
            if value is None
        )
        if missing_or_invalid:
            return missing_or_invalid
        assert (
            isinstance(uri, str) and at is not None and analyst is not None and parsed is not None
        )
        return Citation(
            origin_uri=uri,
            captured_at=at,
            curator=analyst,
            source_id=self.cited_sources.get(reviewed_host(parsed) or ""),
        )

    def _uri(self, value: object) -> SplitResult | None:
        if not isinstance(value, str):
            return None
        # Refuse credentials before committing the original observation file to the archive.
        try:
            parsed = urlsplit(value)
            if parsed.username is not None or any(
                is_secret_query_parameter(name.casefold(), self.secret_names)
                for part in (parsed.query, parsed.fragment)
                for name, _ in parse_qsl(part, keep_blank_values=True)
            ):
                raise RunFailure("payload_invalid")
            valid = valid_web_uri(value)
        except ValueError:
            # Even a malformed authority must keep user information out of the raw input.
            if "@" in value.partition("://")[2].split("/", 1)[0]:
                raise RunFailure("payload_invalid") from None
            return None
        if len(value) > _MAX_URI_LENGTH or parsed.scheme not in {"http", "https"} or not valid:
            return None
        return parsed


def reviewed_host(uri: SplitResult) -> str | None:
    return uri.hostname if uri.scheme == "https" and uri.port in (None, 443) else None


def _capture_time(value: object, archived_at: datetime) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        if not valid_offset_timestamp(value):
            return None
        parsed = utc(value)
    except (ValueError, OverflowError):
        return None
    # A time outside the key range would stop the run, and every rebuild, after the archive write.
    return parsed if parsed <= archived_at and in_key_range(parsed) else None
