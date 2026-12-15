"""Decide whether a contract version change is at least as large as its class."""

from kn.interchange.evolution.model import SemVer

_SATISFIES = {
    "none": frozenset({"none", "patch", "minor", "major"}),
    "patch": frozenset({"patch", "minor", "major"}),
    "minor": frozenset({"minor", "major"}),
    "major": frozenset({"major"}),
}


def required_bump(classification: str, before: SemVer, *, changed: bool) -> str:
    """The smallest bump the change class allows. No differences require no bump."""
    if not changed:
        return "none"
    if classification == "compatible":
        return "patch"
    if classification == "additive":
        return "minor"
    if before.major == 0:
        return "minor"
    return "major"


def actual_bump(before: SemVer, after: SemVer) -> str:
    """The component that increased, or `decrease` when the version went backwards."""
    if after == before:
        return "none"
    if after < before:
        return "decrease"
    if after.major > before.major:
        return "major"
    if after.minor > before.minor:
        return "minor"
    return "patch"


def bump_ok(required: str, actual: str) -> bool:
    """A larger bump satisfies a smaller requirement. A decrease never does."""
    return actual in _SATISFIES.get(required, frozenset())
