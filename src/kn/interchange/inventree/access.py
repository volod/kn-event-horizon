"""The read access an InvenTree instance grants KN, checked against its non-secret profile.

The shell helper (scripts/shared/inventree.sh) calls the API and passes the answers here; this
module sends no request and never sees the token. Run: python -m kn.interchange.inventree.access
--help.
"""

import argparse
import json
import logging
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from kn.interchange.inventree.release import ReleaseError, load_release
from kn.sources.config import load_crawler_config
from kn.sources.config.schema import CrawlerConfigError

INSTANCES = Path("interchange") / "inventree" / "instances"
INSTANCE_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
API_PATH = "/api/"
VIEW = "view"
# The roles kn-exchange always has (docs/design/integrations/inventree.md#vl-itree-requirements).
BASE_ROLES = ("part_category", "part", "purchase_order")
# The view roles that reading each allowlisted resource needs. Parameters, templates, attachments
# and tags have no role of their own.
RESOURCE_ROLES: dict[str, tuple[str, ...]] = {
    "company": ("purchase_order",),
    "part_category": ("part_category",),
    "part": ("part",),
    "manufacturer_part": ("part", "purchase_order"),
    "supplier_part": ("part", "purchase_order"),
    "supplier_price_break": ("purchase_order",),
    "parameter_template": (),
    "parameter": (),
    "attachment": (),
    "tag": (),
    "stock": ("stock", "stock_location"),
}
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


def needed_roles(resources: Iterable[str]) -> tuple[str, ...]:
    """The base roles and the roles that the allowed resources need, without repeats."""
    extra = (role for resource in resources for role in RESOURCE_ROLES[resource])
    return tuple(dict.fromkeys((*BASE_ROLES, *extra)))


def role_problems(answer: dict[str, Any], resources: Iterable[str] | None) -> list[str]:
    """Where GET /api/user/me/roles/ differs from view on exactly the roles KN needs.

    The base roles are always needed. A role beyond them is accepted only when the profile allows
    a resource that needs it.
    """
    needed = needed_roles(resources or ())
    granted = {role: set(rights or ()) for role, rights in (answer.get("roles") or {}).items()}
    missing = [role for role in needed if VIEW not in granted.get(role, set())]
    extra = {
        role: rights - ({VIEW} if role in needed else set())
        for role, rights in sorted(granted.items())
    }
    flags = [flag for flag in ("staff", "superuser") if answer.get(f"is_{flag}")]
    return [
        *(f"{role}: {VIEW} is missing" for role in missing),
        *(f"{role}: {', '.join(sorted(r))} is not allowed" for role, r in extra.items() if r),
        *(f"the user is {flag}" for flag in flags),
    ]


def _document(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except ValueError as error:
        raise AccessError("the instance did not answer with JSON; is it InvenTree?") from error
    if not isinstance(value, dict):
        raise AccessError("the instance did not answer with a JSON object; is it InvenTree?")
    return value


def report(root: Path, url: str, info: str, roles: str, resources: list[str] | None) -> None:
    """Print the versions and the granted view roles, and refuse any other access."""
    release = load_release(root)
    server, answer = _document(info), _document(roles)
    version, api = str(server.get("version")), str(server.get("apiVersion"))
    _print(f"InvenTree {version} (API {api}) at {url}, user {answer.get('username')}")
    if (version, api) != (release.version, str(release.api_version)):
        _print(f"WARNING: the target release is {release.version} (API {release.api_version})")
    if problems := role_problems(answer, resources):
        raise AccessError(
            "the token must be view-only with exactly the KN roles: " + "; ".join(problems)
        )
    granted = answer["roles"]
    _print("Access is view-only: " + ", ".join(sorted(role for role in granted if granted[role])))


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
    reporting = actions.add_parser("report", help="check the instance's answers")
    reporting.add_argument("--info", required=True, help="the body of GET /api/")
    reporting.add_argument("--roles", required=True, help="the body of GET /api/user/me/roles/")
    arguments = parser.parse_args(argv)
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    try:
        resources = None
        if arguments.instance is not None:
            resources = load_instance(
                arguments.root, arguments.instance, arguments.url, arguments.ca_sha256
            )
        if arguments.action == "report":
            report(arguments.root, arguments.url, arguments.info, arguments.roles, resources)
        elif resources is not None:
            _print(f"Profile {arguments.instance} allows: " + ", ".join(resources))
    except (AccessError, ReleaseError) as error:
        LOG.error("ERROR: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
