"""Operator entry for `kn inventree plan` and `kn inventree apply`."""

import argparse
import os
from pathlib import Path

from kn.books.rights import named_audience
from kn.evidence.ranking import DEFAULT_AUDIENCE
from kn.i18n import Translator
from kn.i18n.parser import OperatorParser
from kn.interchange.inventree.export.prepare import apply_export, export_profile_for, plan_export
from kn.interchange.model import EXPORT_POLICIES
from kn.quality.project_root import discover_project_root


def add_parsers(
    actions: "argparse._SubParsersAction[OperatorParser]",
    translator: Translator,
) -> None:
    """Register plan and apply beside probe, schema and profile."""
    planning = actions.add_parser("plan", help=translator.text("cli.inventree_plan_help"))
    planning.add_argument(
        "--instance",
        required=True,
        metavar="ID",
        help=translator.text("cli.inventree_instance_help"),
    )
    planning.add_argument(
        "--profile",
        default=None,
        help=translator.text("cli.inventree_export_profile_help"),
    )
    planning.add_argument("--data-dir", type=Path, help=translator.text("cli.data_dir_help"))
    planning.add_argument(
        "--audience",
        default=DEFAULT_AUDIENCE,
        help=translator.text("cli.interchange_audience_help"),
    )
    planning.add_argument(
        "--permit",
        action="append",
        choices=EXPORT_POLICIES,
        help=translator.text("cli.interchange_permit_help"),
    )
    applying = actions.add_parser("apply", help=translator.text("cli.inventree_apply_help"))
    applying.add_argument(
        "--plan",
        required=True,
        metavar="ID",
        help=translator.text("cli.inventree_plan_id_help"),
    )
    applying.add_argument("--data-dir", type=Path, help=translator.text("cli.data_dir_help"))


def export_operation(args: argparse.Namespace) -> dict[str, object]:
    """Run plan or apply. The caller maps `ExportError` to the InvenTree diagnostic."""
    root = discover_project_root()
    data_dir = root / (args.data_dir or os.environ.get("DATA_DIR") or ".data")
    if args.action == "plan":
        permits = None if args.permit is None else frozenset(args.permit)
        profile = export_profile_for(root, args.instance, args.profile)
        return plan_export(
            root, data_dir, args.instance, profile, named_audience(args.audience, permits)
        )
    return apply_export(root, data_dir, args.plan)
