"""The access an InvenTree instance grants KN, checked against its non-secret profile.

The shell helper (scripts/shared/inventree.sh) calls the API and passes the answers here; this
module sends no request and never sees the token. Run: python -m kn.interchange.inventree.access
--help.
"""

import argparse
import json
import logging
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.interchange.inventree.access_roles import needed_roles, role_problems, write_roles_for
from kn.interchange.inventree.export.profile import load_export_profile
from kn.interchange.inventree.release import ReleaseError, load_release
from kn.sources.config import load_crawler_config
from kn.sources.config.schema import CrawlerConfigError

INSTANCES = Path("interchange") / "inventree" / "instances"
INSTANCE_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
API_PATH = "/api/"
WRITE_DIRECTIONS = frozenset({"export", "bidirectional"})
LOG = logging.getLogger(__name__)


class AccessError(RuntimeError):
    """The instance profile or the access that the instance reports is not usable."""


def load_config(root: Path, instance: str) -> dict[str, Any]:
    """The instance's profile: an adapter_api source that names the instance."""
    if not INSTANCE_ID.fullmatch(instance):
        raise AccessError(f"{instance!r} is not an instance ID (a-z, 0-9 and hyphens)")
    path = INSTANCES / f"{instance}.yaml"
    try:
        config = load_crawler_config(root / path)
    except CrawlerConfigError as error:
        raise AccessError(f"{path}: {error}") from error
    if config["access"]["method"] != "adapter_api":
        raise AccessError(f"{path}: an instance profile has the access method adapter_api")
    source_id = config["identity"]["source_id"]
    if source_id.split(":", 1)[1] != instance:
        raise AccessError(f"{path}: source_id {source_id} does not name the instance {instance}")
    return config


def load_instance(root: Path, instance: str, url: str, ca_sha256: str) -> list[str]:
    """The resources that the instance's profile allows, when it describes this URL and CA."""
    access = load_config(root, instance)["access"]
    return check_access(INSTANCES / f"{instance}.yaml", access, url, ca_sha256)


def check_access(path: Path, access: dict[str, Any], url: str, ca_sha256: str) -> list[str]:
    """Refuse an access block that describes another URL or CA than this host uses."""
    site = url.rstrip("/") + API_PATH
    if access["endpoints"] != [site]:
        raise AccessError(f"{path}: endpoints must be [{site}], the API of KN_INVENTREE_URL")
    expected = access["adapter"].get("ca_sha256")
    if expected is not None and expected != ca_sha256:
        raise AccessError(f"{path}: KN_INVENTREE_CA_FILE does not have the fingerprint ca_sha256")
    resources: list[str] = access["adapter"]["resources"]
    return resources


def write_policy(root: Path, config: dict[str, Any]) -> tuple[tuple[str, ...], bool]:
    """Roles that need add and change, and whether staff is required, for a write approval."""
    exchange = config.get("exchange")
    if not isinstance(exchange, dict) or exchange.get("direction") not in WRITE_DIRECTIONS:
        return (), False
    reference = exchange.get("write_approval_reference")
    if not isinstance(reference, str) or not reference:
        return (), False
    profile = load_export_profile(root, str(exchange["export_profile"]))
    resources = tuple(config["access"]["adapter"]["resources"])
    roles = write_roles_for(
        resources,
        create_parts=profile.create_parts,
        create_categories=profile.create_categories,
    )
    return roles, "parameter_template" in resources


def matching_instance(root: Path, url: str) -> str | None:
    """The instance ID whose profile names this URL, when exactly one does."""
    site = url.rstrip("/") + API_PATH
    directory = root / INSTANCES
    if not directory.is_dir():
        return None
    found: list[str] = []
    for path in sorted(directory.glob("*.yaml")):
        instance = path.stem
        if not INSTANCE_ID.fullmatch(instance):
            continue
        try:
            config = load_crawler_config(path)
        except CrawlerConfigError:
            continue
        if config.get("access", {}).get("endpoints") == [site]:
            found.append(instance)
    return found[0] if len(found) == 1 else None


def _document(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except ValueError as error:
        raise AccessError("the instance did not answer with JSON; is it InvenTree?") from error
    if not isinstance(value, dict):
        raise AccessError("the instance did not answer with a JSON object; is it InvenTree?")
    return value


def report(
    root: Path,
    url: str,
    info: str,
    roles: str,
    resources: list[str] | None,
    write_roles: tuple[str, ...] = (),
    staff: bool = False,
) -> None:
    """Print the versions and the granted roles, and refuse any other access."""
    release = load_release(root)
    server, answer = _document(info), _document(roles)
    version, api = str(server.get("version")), str(server.get("apiVersion"))
    _print(f"InvenTree {version} (API {api}) at {url}, user {answer.get('username')}")
    if (version, api) != (release.version, str(release.api_version)):
        _print(f"WARNING: the target release is {release.version} (API {release.api_version})")
    if problems := role_problems(answer, resources, write_roles, staff=staff):
        need = (
            "the token must have the approved write roles"
            if write_roles
            else "the token must be view-only with exactly the KN roles"
        )
        raise AccessError(need + ": " + "; ".join(problems))
    granted = answer["roles"]
    kind = "write-capable" if write_roles else "view-only"
    _print(f"Access is {kind}: " + ", ".join(sorted(role for role in granted if granted[role])))


def _print(line: str) -> None:
    sys.stdout.write(line + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="project root")
    parser.add_argument("--url", required=True, help="the instance's HTTPS site URL")
    parser.add_argument("--instance", help="instance ID of a profile to check against")
    parser.add_argument("--ca-sha256", default="", help="fingerprint of the CA file in use")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("profile", help="check the profile before any request")
    actions.add_parser("match", help="print the instance ID whose profile names this URL")
    actions.add_parser("policy", help="print the write roles a local grant must apply")
    reporting = actions.add_parser("report", help="check the instance's answers")
    reporting.add_argument("--info", required=True, help="the body of GET /api/")
    reporting.add_argument("--roles", required=True, help="the body of GET /api/user/me/roles/")
    arguments = parser.parse_args(argv)
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    try:
        resources = None
        write_roles: tuple[str, ...] = ()
        staff = False
        instance = arguments.instance or matching_instance(arguments.root, arguments.url)
        if instance is not None:
            resources = load_instance(arguments.root, instance, arguments.url, arguments.ca_sha256)
            write_roles, staff = write_policy(arguments.root, load_config(arguments.root, instance))
        if arguments.action == "report":
            report(
                arguments.root,
                arguments.url,
                arguments.info,
                arguments.roles,
                resources,
                write_roles,
                staff,
            )
        elif arguments.action == "match":
            if instance is None:
                raise AccessError("no instance profile names this URL")
            _print(instance)
        elif arguments.action == "policy":
            if instance is None or not write_roles:
                raise AccessError("a write grant needs a write-approved instance profile")
            _print("view_roles=" + " ".join(needed_roles(resources or ())))
            _print("write_roles=" + " ".join(write_roles))
            _print("staff=" + ("1" if staff else "0"))
        elif resources is not None:
            _print(f"Profile {instance} allows: " + ", ".join(resources))
    except (AccessError, ContractError, ReleaseError) as error:
        LOG.error("ERROR: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
