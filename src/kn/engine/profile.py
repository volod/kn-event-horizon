"""Admit the HTTP snapshot profiles supported by this engine."""

from dataclasses import dataclass, replace
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any, Never, Protocol

from kn.contracts.model import Contract
from kn.contracts.registry import registered_contracts
from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey
from kn.engine.http.pagination import Pagination
from kn.engine.http.policy import HttpPolicy, checked_url
from kn.engine.mapping.rules import MappingRules, compile_mapping
from kn.engine.outcomes import RunFailure
from kn.engine.quality.rules import QualityRules
from kn.engine.sampling import SamplingDecision
from kn.review.model import digest
from kn.sources.config import load_runtime_config
from kn.sources.config.schema import CrawlerConfigError


class MappingProfile(Protocol):
    @property
    def stream(self) -> StreamKey: ...

    @property
    def schema_fingerprint(self) -> str: ...

    @property
    def mapping(self) -> MappingRules | None: ...

    @property
    def quality(self) -> QualityRules | None: ...


@dataclass(frozen=True, slots=True)
class SnapshotProfile:
    stream: StreamKey
    config: dict[str, Any]
    entry_point: str
    schema_fingerprint: str
    config_digest: str
    approver: str
    approval_reference: str
    endpoint: str
    http: HttpPolicy
    retention_days: int
    # None for an authorized sample, which captures without mapping.
    mapping: MappingRules | None
    quality: QualityRules | None
    pagination: Pagination | None
    sampling: SamplingDecision | None

    @property
    def request_budget(self) -> int:
        return self.http.max_requests


def snapshot_profile(path: Path, *, allow_sampling: bool = False) -> SnapshotProfile:
    return http_profile(load_runtime_config(path, allow_sampling=allow_sampling))


def http_profile(
    config: dict[str, Any], contracts: tuple[Contract, ...] | None = None
) -> SnapshotProfile:
    access, cursor, raw, mapping, quality = (
        config[key] for key in ("access", "cursor", "raw", "mapping", "quality")
    )
    if access["method"] != "http_json" or len(access["endpoints"]) != 1:
        _unsupported(("access",), "declare one http_json endpoint")
    if "watches" in access:
        _unsupported(("access", "watches"), "use a snapshot without query watches")
    if cursor["strategy"] != "snapshot_hash" or raw["format"] != "warc":
        _unsupported(("cursor",), "use a snapshot_hash cursor with WARC captures")
    sampling = _sampling_decision(config)
    pagination = None if sampling is not None else Pagination.from_access(access)
    if pagination is not None and any(access["conditional_requests"].values()):
        _unsupported(("access", "conditional_requests"), "disable conditional paged requests")
    if contracts is None:
        contracts = deployed_contracts()
    rules = None if sampling is not None else compile_mapping(mapping, contracts)
    checks = None if rules is None else QualityRules.from_config(quality, rules.number_fields())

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
        config=config,
        entry_point=config["parse"]["entry_point"],
        schema_fingerprint=config["parse"]["schema_fingerprint"],
        config_digest=digest(config),
        approver=config["approval"]["approver"],
        approval_reference=config["approval"]["reference"],
        endpoint=endpoint,
        http=http,
        retention_days=raw["retention_days"],
        mapping=rules,
        quality=checks,
        pagination=pagination,
        sampling=sampling,
    )


@cache
def deployed_contracts() -> tuple[Contract, ...]:
    """Registered contracts are packaged resources, read once per process."""
    return registered_contracts()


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


def _unsupported(location: tuple[str | int, ...], hint: str) -> Never:
    raise CrawlerConfigError(location, "unsupportedProfile", hint)
