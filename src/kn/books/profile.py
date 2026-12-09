"""Admit a reviewed `bulk_file` source whose package profile is the book-ocr package."""

from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, Never

from pydantic import BaseModel, ConfigDict, JsonValue

from kn.books.contract import (
    FIXED_MEMBERS,
    MANIFEST,
    PACKAGE_CONTRACT,
    PACKAGE_VERSION,
    PINNED_CONTRACTS,
)
from kn.books.package import read_book_package
from kn.books.rights import BookPolicy
from kn.engine.packages.adapter import PackageAdapter
from kn.engine.packages.files import PackageLimits
from kn.engine.packages.profile import BULK_FILE
from kn.review.model import digest
from kn.sources.config import load_runtime_config
from kn.sources.config.schema import CrawlerConfigError

BLOB = "blob"
SNAPSHOT_HASH = "snapshot_hash"


class BookOptions(BaseModel):
    """What both import paths check beyond the package: the rights and the document count."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    policy: BookPolicy
    min_documents: int
    max_documents: int


@dataclass(frozen=True, slots=True)
class BookSourceProfile:
    source_id: str
    domain: str
    config_digest: str
    limits: PackageLimits
    options: BookOptions
    approver: str
    approval_reference: str


def book_source_profile(path: Path) -> BookSourceProfile:
    """The same admission as `kn source run`: a reviewed, enabled profile with its evidence."""
    config = load_runtime_config(path)
    validate_book_config(config)
    _check_parser(config["parse"])
    package = config["access"]["package"]
    return BookSourceProfile(
        source_id=config["identity"]["source_id"],
        domain=config["identity"]["source_id"].split(":", 1)[0],
        config_digest=digest(config),
        limits=PackageLimits.from_profile(package),
        options=book_options(config),
        approver=config["approval"]["approver"],
        approval_reference=config["approval"]["reference"],
    )


def validate_book_config(config: dict[str, Any]) -> None:
    access, raw = config["access"], config["raw"]
    package = access.get("package")
    if access["method"] != BULK_FILE or package is None:
        _unsupported(("access",), "declare a bulk_file source with a package profile")
    contract = package["dataset_contract"]
    if (contract["id"], contract["version"]) != (PACKAGE_CONTRACT, PACKAGE_VERSION):
        _unsupported(
            ("access", "package", "dataset_contract"),
            "pin the reviewed book-ocr knowledge package contract",
        )
    expected = {item["path"] for item in package["expected_files"]}
    if not {MANIFEST, *FIXED_MEMBERS} <= expected:
        _unsupported(
            ("access", "package", "expected_files"), "list every fixed book package member"
        )
    if config["parse"]["schema_fingerprint"] != PINNED_CONTRACTS[PACKAGE_CONTRACT][1]:
        _unsupported(("parse", "schema_fingerprint"), "pin the reviewed package schema digest")
    if raw["format"] != BLOB or config["cursor"]["strategy"] != SNAPSHOT_HASH:
        _unsupported(("raw", "format"), "archive book packages as blobs by snapshot hash")


def book_policy(config: dict[str, Any]) -> BookPolicy:
    rights = config["rights"]
    return BookPolicy(
        licence=rights["licence"],
        export_policy=rights["export_policy"],
        redistribution=config["raw"]["redistribution"],
        owner_export_approved=bool(rights.get("owner_export_approval_reference")),
    )


def book_options(config: dict[str, Any]) -> BookOptions:
    volume = config["quality"]["expected_volume"]
    return BookOptions(
        policy=book_policy(config), min_documents=volume["min"], max_documents=volume["max"]
    )


def book_replay_options(config: dict[str, Any]) -> dict[str, JsonValue]:
    validate_book_config(config)
    return book_options(config).model_dump(mode="json")


def profile_summary(profile: BookSourceProfile) -> dict[str, Any]:
    return {
        "source_id": profile.source_id,
        "config_digest": profile.config_digest,
        "approval_reference": profile.approval_reference,
    }


def _check_parser(parse: dict[str, Any]) -> None:
    """Accept the book adapter and existing profiles that name the shared reader."""
    module, _, name = parse["entry_point"].partition(":")
    try:
        parser = getattr(import_module(module), name, None)
    except ImportError:
        parser = None
    if parser is not read_book_package and not (
        isinstance(parser, PackageAdapter) and parser.configure is book_replay_options
    ):
        raise CrawlerConfigError(
            ("parse", "entry_point"), "parserUnavailable", "name the shared book package reader"
        )


def _unsupported(location: tuple[str | int, ...], hint: str) -> Never:
    raise CrawlerConfigError(location, "unsupportedProfile", hint)
