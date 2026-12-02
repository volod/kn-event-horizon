"""Admit the single-response snapshot profile supported by this engine."""

from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Never

from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey
from kn.engine.http.policy import HttpPolicy, checked_url
from kn.engine.outcomes import RunFailure
from kn.engine.sampling import SamplingDecision
from kn.review.model import digest
from kn.sources.config import load_runtime_config
from kn.sources.config.schema import CrawlerConfigError


@dataclass(frozen=True, slots=True)
class SnapshotProfile:
    stream: StreamKey
    entry_point: str
    schema_fingerprint: str
    config_digest: str
    approver: str
    approval_reference: str
    endpoint: str
    http: HttpPolicy
    retention_days: int
    record_key: tuple[str, ...]
    fields: tuple[tuple[str, str], ...]
    required_fields: frozenset[str]
    min_records: int
    max_records: int
    sampling: SamplingDecision | None

    @property
    def request_budget(self) -> int:
        return self.http.max_requests


def snapshot_profile(path: Path, *, allow_sampling: bool = False) -> SnapshotProfile:
    return http_profile(load_runtime_config(path, allow_sampling=allow_sampling))


def http_profile(config: dict[str, Any]) -> SnapshotProfile:
    access, cursor, raw, mapping, quality = (
        config[key] for key in ("access", "cursor", "raw", "mapping", "quality")
    )
    if access["method"] != "http_json" or len(access["endpoints"]) != 1:
        _unsupported(("access",), "declare one http_json endpoint")
    if access.keys() & {"pagination", "watches"}:
        _unsupported(("access",), "use a single snapshot without pagination or watches")
    if cursor["strategy"] != "snapshot_hash" or raw["format"] != "warc":
        _unsupported(("cursor",), "use a snapshot_hash cursor with WARC captures")
    sampling = _sampling_decision(config)
    if sampling is None:
        _check_mapping(mapping, quality)

    endpoint = access["endpoints"][0]
    http = HttpPolicy.from_access(access)
    if sampling is not None:
        http = replace(
            http,
            allow_redirects=False,
            etag=False,
            last_modified=False,
            max_requests=min(http.max_requests, sampling.max_requests),
        )
    try:
        checked_url(http, endpoint)
    except RunFailure:
        _unsupported(("access", "endpoints", 0), "use a valid allowlisted HTTPS endpoint")
    return SnapshotProfile(
        stream=StreamKey(
            config["identity"]["source_id"],
            DEFAULT_SCOPE,
            LIVE_NAMESPACE if sampling is None else f"sample-{sampling.key}",
        ),
        entry_point=config["parse"]["entry_point"],
        schema_fingerprint=config["parse"]["schema_fingerprint"],
        config_digest=digest(config),
        approver=config["approval"]["approver"],
        approval_reference=config["approval"]["reference"],
        endpoint=endpoint,
        http=http,
        retention_days=raw["retention_days"],
        record_key=tuple(mapping["record_key"]),
        fields=tuple((entry["native"], entry["field_id"]) for entry in mapping["fields"]),
        required_fields=frozenset(quality["required_fields"]),
        min_records=quality["expected_volume"]["min"],
        max_records=quality["expected_volume"]["max"],
        sampling=sampling,
    )


def _sampling_decision(config: dict[str, Any]) -> SamplingDecision | None:
    approval = config["approval"]
    if approval["state"] != "sampling_authorized":
        return None
    limits = approval["sampling"]
    decision = SamplingDecision(
        key=digest((config["identity"]["source_id"], approval["reference"])),
        scope_digest=digest((approval, config["access"], config["raw"], config["rights"])),
        expires_at=datetime.fromisoformat(limits["expires_at"]),
        max_requests=limits["max_requests"],
        max_bytes=limits["max_bytes"],
    )
    decision.check_expiry()
    return decision


def _check_mapping(mapping: dict[str, Any], quality: dict[str, Any]) -> None:
    fields = mapping["fields"]
    if (
        any(mapping[name] for name in mapping.keys() - {"record_key", "fields"})
        or not fields
        or any("unit" in entry for entry in fields)
        or len({entry["field_id"] for entry in fields}) != len(fields)
    ):
        _unsupported(("mapping",), "declare unique text fields and a native record key")
    if quality["ranges"]:
        _unsupported(("quality", "ranges"), "use text-only snapshot validation")


def _unsupported(location: tuple[str | int, ...], hint: str) -> Never:
    raise CrawlerConfigError(location, "unsupportedProfile", hint)
