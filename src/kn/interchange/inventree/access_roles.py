"""Role checks for an InvenTree token: view-only reads, or the approved write set."""

from collections.abc import Iterable
from typing import Any

VIEW = "view"
ADD = "add"
CHANGE = "change"
WRITE_RIGHTS = frozenset({VIEW, ADD, CHANGE})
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
# Roles that need add and change when KN writes the resource. Parameters and attachments
# follow the linked model. Templates need staff. Tags and stock are not written.
WRITE_RESOURCE_ROLES: dict[str, tuple[str, ...]] = {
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
    "stock": (),
}


def write_roles_for(
    resources: Iterable[str], *, create_parts: bool, create_categories: bool
) -> tuple[str, ...]:
    """Roles that need add and change for a write-approved profile."""
    allowed = tuple(resources)
    names = frozenset(allowed)
    needed: list[str] = []
    for resource in allowed:
        if resource == "part_category" and not create_categories:
            continue
        if (
            resource == "part"
            and not create_parts
            and "manufacturer_part" not in names
            and "supplier_part" not in names
        ):
            continue
        needed.extend(WRITE_RESOURCE_ROLES.get(resource, ()))
    unique = dict.fromkeys(needed)
    return tuple(role for role in BASE_ROLES if role in unique) + tuple(
        role for role in unique if role not in BASE_ROLES
    )


def needed_roles(resources: Iterable[str]) -> tuple[str, ...]:
    """The base roles and the roles that the allowed resources need, without repeats."""
    extra = (role for resource in resources for role in RESOURCE_ROLES[resource])
    return tuple(dict.fromkeys((*BASE_ROLES, *extra)))


def role_problems(
    answer: dict[str, Any],
    resources: Iterable[str] | None,
    write_roles: Iterable[str] = (),
    *,
    staff: bool = False,
) -> list[str]:
    """Where GET /api/user/me/roles/ differs from the access KN needs.

    The base roles are always needed. A role beyond them is accepted only when the profile allows
    a resource that needs it. A write approval adds add and change on the roles that profile
    writes, and staff, and still refuses delete and superuser.
    """
    needed = needed_roles(resources or ())
    writes = frozenset(write_roles)
    granted = {role: set(rights or ()) for role, rights in (answer.get("roles") or {}).items()}
    return [
        *_missing_rights(needed, writes, granted),
        *_extra_rights(needed, writes, granted),
        *_flag_problems(answer, staff),
    ]


def _missing_rights(
    needed: tuple[str, ...], writes: frozenset[str], granted: dict[str, set[str]]
) -> list[str]:
    missing = [f"{role}: {VIEW} is missing" for role in needed if VIEW not in granted.get(role, ())]
    missing.extend(
        f"{role}: {right} is missing"
        for role in writes
        for right in (ADD, CHANGE)
        if right not in granted.get(role, ())
    )
    return missing


def _extra_rights(
    needed: tuple[str, ...], writes: frozenset[str], granted: dict[str, set[str]]
) -> list[str]:
    problems = []
    for role, rights in sorted(granted.items()):
        allowed = WRITE_RIGHTS if role in writes else {VIEW} if role in needed else set()
        extra = rights - allowed
        if extra:
            problems.append(f"{role}: {', '.join(sorted(extra))} is not allowed")
    return problems


def _flag_problems(answer: dict[str, Any], staff: bool) -> list[str]:
    problems = []
    if staff and not answer.get("is_staff"):
        problems.append("the user is not staff")
    if not staff and answer.get("is_staff"):
        problems.append("the user is staff")
    if answer.get("is_superuser"):
        problems.append("the user is superuser")
    return problems
