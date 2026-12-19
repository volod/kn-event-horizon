"""The access rules of an InvenTree instance: roles and the non-secret profile."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from kn.interchange.inventree.access import (
    INSTANCES,
    AccessError,
    load_config,
    load_instance,
    main,
    matching_instance,
    write_policy,
)
from kn.interchange.inventree.access_roles import (
    BASE_ROLES,
    RESOURCE_ROLES,
    WRITE_RESOURCE_ROLES,
    role_problems,
    write_roles_for,
)
from kn.sources.config import load_crawler_config

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = PROJECT_ROOT / "docs" / "guide" / "templates" / "inventree-instance.yaml"
SCHEMA = PROJECT_ROOT / "src" / "kn" / "sources" / "config" / "crawler.schema.json"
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


def test_the_checked_in_instance_is_write_approved_and_fits_any_host() -> None:
    config = load_crawler_config(PROJECT_ROOT / INSTANCES / "vl-itree.yaml")
    access = config["access"]
    assert config["approval"]["state"] == "enabled"
    assert config["rights"]["permission"] == "granted"
    assert config["rights"]["export_policy"] == "owner_private"
    assert config["exchange"] == {
        "direction": "bidirectional",
        "export_profile": "vl-itree",
        "field_ownership": [],
        "write_approval_reference": "approve-inventree-write-exchange-0115",
    }
    assert access["endpoints"] == ["https://inventree.localhost:18443/api/"]
    assert "stock" not in access["adapter"]["resources"]
    # Every host generates its own CA, so any fingerprint must do.
    for fingerprint in (FINGERPRINT, "1" * 64):
        assert load_instance(
            PROJECT_ROOT, "vl-itree", "https://inventree.localhost:18443", fingerprint
        )


def test_every_resource_the_profile_schema_allows_has_its_roles() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="ascii"))
    resources = schema["$defs"]["adapter"]["properties"]["resources"]["items"]["enum"]
    assert set(resources) == set(RESOURCE_ROLES) == set(WRITE_RESOURCE_ROLES)
    assert "supplier_price_break" in resources


def test_the_shell_grants_the_same_base_roles() -> None:
    text = (PROJECT_ROOT / "scripts" / "shared" / "inventree-local.sh").read_text(encoding="utf-8")
    assert f'KN_INVENTREE_VIEW_ROLES="{" ".join(BASE_ROLES)}"' in text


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
    ("roles", "problem"),
    [
        (_roles(part=["view", "change"]), "part: change"),
        (_roles(sales_order=["view"]), "sales_order: view"),
        (_roles(stock=["view"]), "stock: view"),
        (_roles(part_category=[]), "part_category: view is missing"),
        ({**_roles(), "is_staff": True}, "staff"),
        ({**_roles(), "is_superuser": True}, "superuser"),
        ({"username": "kn-exchange", "roles": None}, "part: view is missing"),
    ],
)
def test_other_access_is_named(roles: dict[str, Any], problem: str) -> None:
    assert any(problem in line for line in role_problems(roles, None))


def test_stock_roles_need_a_profile_that_allows_stock() -> None:
    roles = _roles(stock=["view"], stock_location=["view"])
    assert role_problems(roles, ["part"])
    assert role_problems(roles, ["part", "stock"]) == []
    assert role_problems(_roles(), ["part", "stock"]) == [
        "stock: view is missing",
        "stock_location: view is missing",
    ]


def test_a_matching_profile_gives_its_resources(tmp_path: Path) -> None:
    _profile(tmp_path, resources=["part", "supplier_price_break"])
    assert load_instance(tmp_path, "example-inventree", URL + "/", FINGERPRINT) == [
        "part",
        "supplier_price_break",
    ]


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


def test_the_file_name_is_the_instance_id_of_the_source(tmp_path: Path) -> None:
    _profile(tmp_path, instance="renamed")
    with pytest.raises(AccessError, match="source_id"):
        load_instance(tmp_path, "renamed", URL, FINGERPRINT)


def test_another_kind_of_source_profile_is_refused(tmp_path: Path) -> None:
    path = _profile(tmp_path)
    other = PROJECT_ROOT / "docs" / "guide" / "templates" / "source-crawler-config.yaml"
    path.write_text(other.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(AccessError, match="adapter_api"):
        load_instance(tmp_path, "example-inventree", URL, FINGERPRINT)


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
