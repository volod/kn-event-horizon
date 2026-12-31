"""The access rules of an InvenTree instance: roles and the non-secret profile."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from kn.interchange.inventree.access import (
    AccessError,
    load_config,
    load_instance,
    main,
    matching_instance,
    write_policy,
)
from kn.interchange.inventree.access_roles import (
    BASE_ROLES,
    role_problems,
    write_roles_for,
)
from kn.sources.config import load_crawler_config

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = PROJECT_ROOT / "docs" / "guide" / "templates" / "inventree-instance.yaml"
URL = "https://inventree.example.com:8443"
FINGERPRINT = "0" * 64
VIEW = {role: ["view"] for role in BASE_ROLES}
INFO = json.dumps({"version": "1.7.6", "apiVersion": 570})


def _profile(root: Path, instance: str = "example-inventree", **adapter: Any) -> Path:
    config = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    config["access"]["adapter"].update(adapter)
    path = root / "interchange" / "inventree" / "instances" / f"{instance}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def _roles(**changes: Any) -> dict[str, Any]:
    return {"username": "kn-exchange", "roles": {**VIEW, "bom": None, **changes}}


def test_the_template_is_a_valid_read_only_candidate_without_secrets() -> None:
    config = load_crawler_config(TEMPLATE)
    assert config["approval"] == {"state": "candidate"}
    assert config["rights"] == {"permission": "pending"}
    assert config["exchange"]["direction"] == "import"
    assert config["raw"]["redistribution"] == "forbidden"
    assert config["access"]["auth_env"] == "KN_INVENTREE_TOKEN_FILE"
    assert "stock" not in config["access"]["adapter"]["resources"]


WRITE_ROLES = {
    "username": "kn-exchange",
    "is_staff": True,
    "roles": {
        "part": ["view", "add", "change"],
        "part_category": ["view"],
        "purchase_order": ["view", "add", "change"],
        "bom": None,
    },
}


def test_write_roles_follow_the_export_profile() -> None:
    resources = ("company", "part_category", "part", "manufacturer_part")
    assert write_roles_for(resources, create_parts=True, create_categories=False) == (
        "part",
        "purchase_order",
    )
    assert write_roles_for(resources, create_parts=True, create_categories=True) == (
        "part_category",
        "part",
        "purchase_order",
    )


def test_the_owner_profile_needs_write_roles_and_staff() -> None:
    config = load_config(PROJECT_ROOT, "vl-itree")
    assert write_policy(PROJECT_ROOT, config) == (("part", "purchase_order"), True)
    assert write_policy(PROJECT_ROOT, load_config(PROJECT_ROOT, "kn-inventree-dev")) == ((), False)
    assert matching_instance(PROJECT_ROOT, "https://inventree.localhost:18443") == "vl-itree"
    assert matching_instance(PROJECT_ROOT, "https://inventree-dev.localhost:48443") == (
        "kn-inventree-dev"
    )
    assert matching_instance(PROJECT_ROOT, URL) is None


def test_exactly_the_three_view_roles_are_accepted() -> None:
    assert role_problems(_roles(), None) == []


def test_the_approved_write_roles_are_accepted() -> None:
    assert role_problems(WRITE_ROLES, None, ("part", "purchase_order"), staff=True) == []


@pytest.mark.parametrize(
    ("roles", "problem"),
    [
        ({**WRITE_ROLES, "is_staff": False}, "not staff"),
        ({**WRITE_ROLES, "is_superuser": True}, "superuser"),
        (
            {
                **WRITE_ROLES,
                "roles": {**WRITE_ROLES["roles"], "part": ["view", "add", "change", "delete"]},
            },
            "part: delete",
        ),
        (
            {**WRITE_ROLES, "roles": {**WRITE_ROLES["roles"], "part": ["view"]}},
            "part: add is missing",
        ),
        (
            {
                **WRITE_ROLES,
                "roles": {**WRITE_ROLES["roles"], "part_category": ["view", "add"]},
            },
            "part_category: add",
        ),
    ],
)
def test_other_write_access_is_named(roles: dict[str, Any], problem: str) -> None:
    found = role_problems(roles, None, ("part", "purchase_order"), staff=True)
    assert any(problem in line for line in found)


@pytest.mark.parametrize(
    ("instance", "url", "fingerprint", "message"),
    [
        ("example-inventree", "https://other.example.com:8443", FINGERPRINT, "KN_INVENTREE_URL"),
        ("example-inventree", "https://inventree.example.com", FINGERPRINT, "KN_INVENTREE_URL"),
        ("example-inventree", URL, "1" * 64, "ca_sha256"),
        ("another", URL, FINGERPRINT, "instances/another.yaml"),
        ("../instances/example-inventree", URL, FINGERPRINT, "instance ID"),
        ("example-inventree\n", URL, FINGERPRINT, "instance ID"),
    ],
)
def test_a_profile_of_another_endpoint_ca_or_name_is_refused(
    tmp_path: Path, instance: str, url: str, fingerprint: str, message: str
) -> None:
    _profile(tmp_path)
    with pytest.raises(AccessError, match=message):
        load_instance(tmp_path, instance, url, fingerprint)


def test_the_report_names_versions_and_fails_on_other_access(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["--root", str(PROJECT_ROOT), "--url", URL, "report", "--info", INFO, "--roles"]
    assert main([*command, json.dumps(_roles())]) == 0
    assert "InvenTree 1.7.6 (API 570)" in capsys.readouterr().out
    owner = [
        "--root",
        str(PROJECT_ROOT),
        "--url",
        "https://inventree.localhost:18443",
        "report",
        "--info",
        INFO,
        "--roles",
    ]
    assert main([*owner, json.dumps(_roles())]) == 1
    assert main([*owner, json.dumps(WRITE_ROLES)]) == 0
    assert "write-capable" in capsys.readouterr().out
    policy = [
        "--root",
        str(PROJECT_ROOT),
        "--url",
        "https://inventree.localhost:18443",
        "policy",
    ]
    assert main(policy) == 0
    printed = capsys.readouterr().out
    assert "write_roles=part purchase_order" in printed
    assert "staff=1" in printed
    match = [
        "--root",
        str(PROJECT_ROOT),
        "--url",
        "https://inventree.localhost:18443",
        "match",
    ]
    assert main(match) == 0
    assert capsys.readouterr().out.strip() == "vl-itree"
    assert main(["--root", str(PROJECT_ROOT), "--url", URL, "policy"]) == 1
    assert main([*command, json.dumps(_roles(sales_order=["view"]))]) == 1
    assert main([*command, "not json"]) == 1
    assert main([*command, "[]"]) == 1
    _profile(tmp_path)
    profile = ["--root", str(tmp_path), "--url", URL, "--instance", "example-inventree"]
    assert main([*profile, "--ca-sha256", FINGERPRINT, "profile"]) == 0
    assert "supplier_price_break" in capsys.readouterr().out
    assert main([*profile, "--ca-sha256", "1" * 64, "profile"]) == 1
