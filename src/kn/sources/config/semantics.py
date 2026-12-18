"""Check cross-field constraints that the crawler schema cannot express."""

from collections.abc import Hashable, Iterable
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from kn.archive.inputs import is_secret_query_parameter
from kn.contracts.diagnostics import Location
from kn.sources.config.schedule import schedule_problem
from kn.sources.config.schema import CrawlerConfigError

_RAW_REDISTRIBUTION = {
    "owner_private": {"forbidden"},
    "forbidden": {"forbidden"},
    "restricted": {"forbidden", "restricted"},
    "permitted": {"forbidden", "restricted", "permitted"},
}


def _reviewed_ids() -> set[str]:
    from kn.sources.seeds import reviewed_catalogue

    return {row["source_id"] for row in reviewed_catalogue(validate_profiles=False)}


def _identity(config: dict[str, Any], *, offline_catalogue: bool) -> str:
    source_id: str = config["identity"]["source_id"]
    domain = source_id.split(":", 1)[0]
    if not config["parse"]["entry_point"].startswith(f"kn.domains.{domain}."):
        raise CrawlerConfigError(
            ("parse", "entry_point"), "parserDomain", "use the source ID's domain namespace"
        )
    if (
        offline_catalogue
        and config["approval"]["state"] == "enabled"
        and source_id not in _reviewed_ids()
    ):
        raise CrawlerConfigError(
            ("identity", "source_id"), "catalogueReference", "use an exact reviewed catalogue ID"
        )
    return domain


def _unique(values: Iterable[Hashable], location: Location) -> None:
    seen: set[Hashable] = set()
    for index, value in enumerate(values):
        if value in seen:
            raise CrawlerConfigError((*location, index), "duplicateKey", "use unique keys")
        seen.add(value)


def _ordered(lower: float, upper: float, location: Location) -> None:
    if lower > upper:
        raise CrawlerConfigError(
            location, "range", "keep the lower bound at or below the upper bound"
        )


def _endpoints(access: dict[str, Any]) -> None:
    allowed_hosts = set(access.get("allowed_hosts", ()))
    secret_names = frozenset(name.casefold() for name in access.get("secret_query_parameters", ()))
    for index, endpoint in enumerate(access.get("endpoints", ())):
        location = ("access", "endpoints", index)
        parsed = urlsplit(endpoint)
        if parsed.hostname not in allowed_hosts:
            raise CrawlerConfigError(location, "allowedHost", "use an exact allowlisted host")
        if any(
            is_secret_query_parameter(key.casefold(), secret_names)
            for key, _ in parse_qsl(parsed.query, keep_blank_values=True)
        ):
            raise CrawlerConfigError(
                location, "secretQuery", "supply secrets through an environment alias"
            )


def _access(config: dict[str, Any], domain: str, *, offline_catalogue: bool) -> None:
    access = config["access"]
    _endpoints(access)
    if curated := access.get("curated"):
        _curation(config, curated, domain, offline_catalogue=offline_catalogue)
    if package := access.get("package"):
        location = ("access", "package")
        expected = package["expected_files"]
        _unique((file["path"] for file in expected), (*location, "expected_files"))
        _ordered(len(expected), package["limits"]["max_files"], (*location, "limits", "max_files"))
        if (dialect := package.get("csv_dialect")) and dialect["delimiter"] == dialect["quotechar"]:
            raise CrawlerConfigError(
                (*location, "csv_dialect", "quotechar"),
                "csvDialect",
                "use a quote character distinct from the delimiter",
            )
    _watches(access.get("watches", []), config["cursor"])


def _curation(
    config: dict[str, Any], curated: dict[str, Any], domain: str, *, offline_catalogue: bool
) -> None:
    location = ("access", "curated")
    if curated["directory"].split("/")[:3] != ["domains", domain, "curation"]:
        raise CrawlerConfigError(
            (*location, "directory"), "curationPath", "use the domain curation directory"
        )
    fields = [curated[field] for field in ("uri_field", "capture_time_field", "curator_field")]
    _unique(fields, location)
    if "capture_file" in fields:
        raise CrawlerConfigError(location, "citationField", "reserve capture_file for page copies")
    cited = set(curated.get("cited_sources", {}).values())
    if config["identity"]["source_id"] in cited or (
        cited and offline_catalogue and not cited <= _reviewed_ids()
    ):
        raise CrawlerConfigError(
            (*location, "cited_sources"),
            "catalogueReference",
            "cite known catalogue sources distinct from the curation source",
        )


def _watches(watches: list[dict[str, Any]], cursor: dict[str, Any]) -> None:
    _unique((watch["id"] for watch in watches), ("access", "watches"))
    for index, watch in enumerate(watches):
        location = ("access", "watches", index)
        _ordered(
            watch["min_window_seconds"],
            watch["lookback_seconds"],
            (*location, "min_window_seconds"),
        )
        _ordered(
            cursor["overlap_seconds"], watch["lookback_seconds"], (*location, "lookback_seconds")
        )


def _rights(config: dict[str, Any]) -> None:
    rights = config["rights"]
    raw = config["raw"]
    if "retention_days" in rights:
        _ordered(raw["retention_days"], rights["retention_days"], ("raw", "retention_days"))
    adapter = config["access"]["method"] == "adapter_api"
    policy = rights.get("export_policy", "owner_private" if adapter else None)
    if policy is not None and raw["redistribution"] not in _RAW_REDISTRIBUTION[policy]:
        raise CrawlerConfigError(
            ("raw", "redistribution"),
            "ownerPrivate"
            if adapter and policy in {"owner_private", "forbidden"}
            else "exportPolicy",
            "keep raw redistribution within reviewed export rights",
        )
    if (
        adapter
        and policy in {"restricted", "permitted"}
        and "owner_export_approval_reference" not in rights
    ):
        raise CrawlerConfigError(
            ("rights", "owner_export_approval_reference"),
            "ownerPrivate",
            "record owner approval before changing the private export policy",
        )


def _data_rules(config: dict[str, Any]) -> None:
    quality = config["quality"]
    locations = (("quality", "expected_volume"), ("monitoring", "expected_records"))
    for block, key in locations:
        bounds = config[block][key]
        _ordered(bounds["min"], bounds["max"], (block, key, "max"))
    _unique((item["field"] for item in quality["ranges"]), ("quality", "ranges"))
    for index, item in enumerate(quality["ranges"]):
        _ordered(item["min"], item["max"], ("quality", "ranges", index, "max"))
    _unique(
        (tuple(sorted(rule["condition"].items())) for rule in config["errors"]),
        ("errors",),
    )
    _unique(
        (
            (item["resource"], item["field_id"])
            for item in config.get("exchange", {}).get("field_ownership", [])
        ),
        ("exchange", "field_ownership"),
    )


def validate_semantics(config: dict[str, Any], *, offline_catalogue: bool = True) -> None:
    """Validate relationships between individual schema-valid entries."""
    domain = _identity(config, offline_catalogue=offline_catalogue)
    cron = config["schedule"].get("cron")
    if cron is not None and (problem := schedule_problem(cron)):
        raise CrawlerConfigError(("schedule", "cron"), *problem)
    cursor = config["cursor"]
    if cursor["strategy"] == "window":
        _ordered(cursor["overlap_seconds"], cursor["window_seconds"], ("cursor", "overlap_seconds"))
    _sampling(config)
    _access(config, domain, offline_catalogue=offline_catalogue)
    _data_rules(config)
    _rights(config)


def _sampling(config: dict[str, Any]) -> None:
    approval = config["approval"]
    if approval["state"] != "sampling_authorized":
        return
    endpoints = set(config["access"].get("endpoints", ()))
    if not endpoints or not endpoints <= set(approval["sampling"]["endpoints"]):
        raise CrawlerConfigError(
            ("access", "endpoints"), "samplingEndpoint", "use only approved sample endpoints"
        )
    if config["rights"].get("permission") != "granted":
        raise CrawlerConfigError(
            ("rights", "permission"), "samplingPermission", "record granted permission"
        )
    if config["raw"]["redistribution"] != "forbidden":
        raise CrawlerConfigError(
            ("raw", "redistribution"), "samplingRedistribution", "keep sample captures internal"
        )
