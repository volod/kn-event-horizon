"""Operator entry for interchange export, import, and validate."""

import argparse
import io
import json
import os
from pathlib import Path
from zipfile import ZipFile

from kn.books.rights import named_audience
from kn.db.connection import engine_from_env
from kn.evidence.ranking import DEFAULT_AUDIENCE
from kn.i18n import Translator
from kn.i18n.parser import OperatorParser
from kn.interchange.export.package import (
    build_package,
    publish_package,
    verify_bytes,
    verify_package,
)
from kn.interchange.export.query import read_snapshot
from kn.interchange.load import load
from kn.interchange.model import EXPORT_POLICIES
from kn.quality.project_root import discover_project_root


def add_package_parsers(
    actions: "argparse._SubParsersAction[OperatorParser]", translator: Translator
) -> None:
    """Register export and validate beside the schema diff."""
    export = actions.add_parser("export", help=translator.text("cli.interchange_export_help"))
    export.add_argument("--data-dir", type=Path, help=translator.text("cli.data_dir_help"))
    export.add_argument("--since", help=translator.text("cli.interchange_since_help"))
    export.add_argument(
        "--audience",
        default=DEFAULT_AUDIENCE,
        help=translator.text("cli.interchange_audience_help"),
    )
    export.add_argument(
        "--permit",
        action="append",
        metavar="RIGHTS",
        help=translator.text("cli.interchange_permit_help"),
    )
    export.add_argument("--producer", help=translator.text("cli.interchange_producer_help"))
    export.add_argument(
        "--class",
        action="append",
        dest="classes",
        help=translator.text("cli.interchange_class_help"),
    )
    export.add_argument(
        "--rights-profile",
        choices=EXPORT_POLICIES,
        default="permitted",
        help=translator.text("cli.interchange_rights_help"),
    )
    validate = actions.add_parser("validate", help=translator.text("cli.interchange_validate_help"))
    validate.add_argument(
        "package", type=Path, help=translator.text("cli.interchange_package_help")
    )
    imported = actions.add_parser("import", help=translator.text("cli.interchange_import_help"))
    imported.add_argument(
        "package", type=Path, help=translator.text("cli.interchange_package_help")
    )
    imported.add_argument("--data-dir", type=Path, help=translator.text("cli.data_dir_help"))
    imported.add_argument(
        "--producer", help=translator.text("cli.interchange_import_producer_help")
    )


def export_operation(args: argparse.Namespace) -> dict[str, object]:
    """Export one repeatable snapshot and publish the verified ZIP."""
    root = discover_project_root()
    contract = load(root)
    permits = args.permit
    audience = named_audience(str(args.audience), None if permits is None else frozenset(permits))
    producer = args.producer or os.environ.get("KN_INSTANCE_ID", "local")
    classes = args.classes
    engine = engine_from_env()
    try:
        with engine.connect() as base:
            connection = base.execution_options(
                isolation_level="REPEATABLE READ",
                postgresql_readonly=True,
            )
            with connection.begin():
                snapshot = read_snapshot(connection, audience.name)
    finally:
        engine.dispose()
    payload = build_package(
        snapshot,
        contract,
        audience,
        producer_instance_id=str(producer),
        watermark=args.since,
        rights_profile=str(args.rights_profile),
        classes=None if classes is None else frozenset(classes),
    )

    def _checked(body: bytes) -> None:
        verify_bytes(body, contract)

    path = publish_package(_data_dir(args), payload, _checked)
    report = verify_bytes(payload, contract)
    return {
        "contract_version": report["contract_version"],
        "excluded": _excluded(payload),
        "kind": "delta" if args.since else "full",
        "path": str(path),
        "records": report["records"],
        "run_id": path.parent.name,
        "status": "exported",
    }


def import_operation(args: argparse.Namespace) -> dict[str, object]:
    """Commit one package and load it through the ingestion engine."""
    from kn.interchange.importer import import_package

    producer = args.producer
    return import_package(
        args.package, _data_dir(args), producer=None if producer is None else str(producer)
    )


def validate_operation(path: Path) -> dict[str, object]:
    """Check a package file against the contract version it declares."""
    report = verify_package(path, load(discover_project_root()))
    return {"path": str(path), "status": "valid", **report}


def _data_dir(args: argparse.Namespace) -> Path:
    raw = args.data_dir
    directory = Path(os.environ.get("DATA_DIR", ".data")) if raw is None else Path(raw)
    if not directory.is_absolute():
        directory = discover_project_root() / directory
    return directory


def _excluded(payload: bytes) -> int:
    with ZipFile(io.BytesIO(payload)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    return sum(int(item["count"]) for item in manifest["excluded_counts"])
