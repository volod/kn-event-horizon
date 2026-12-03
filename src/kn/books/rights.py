"""Bind the package's declared class to the source's reviewed rights.

`local-only` takes KN's most restrictive policy: nothing reaches a dashboard, an Obsidian
export, or an interchange package. `redistributable` is only the operator's declaration, so
KN's own reviewed export policy still decides; the package can narrow it, never widen it.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from kn.books.contract import LOCAL_ONLY
from kn.engine.packages.files import PackageError

type Audience = Literal["none", "owner", "shared"]

_LOCAL_ONLY_POLICIES = frozenset({"forbidden", "owner_private"})
_FORBIDDEN = "forbidden"
_PERMITTED = "permitted"
_OWNER_PRIVATE = "owner_private"


class BookPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    licence: str
    export_policy: Literal["forbidden", "owner_private", "restricted", "permitted"]
    redistribution: Literal["forbidden", "restricted", "permitted"]
    owner_export_approved: bool


@dataclass(frozen=True, slots=True)
class BookRights:
    licence: str
    export_policy: str
    audience: Audience

    def row(self) -> dict[str, str]:
        return {
            "licence": self.licence,
            "export_policy": self.export_policy,
            "export_audience": self.audience,
        }


def book_rights(profile: BookPolicy, licence: str) -> BookRights:
    if profile.licence != licence:
        raise PackageError("licence_mismatch")
    if licence == LOCAL_ONLY and (
        profile.export_policy not in _LOCAL_ONLY_POLICIES or profile.redistribution != _FORBIDDEN
    ):
        raise PackageError("rights_exceed_licence")
    return BookRights(licence, profile.export_policy, export_audience(profile))


def export_audience(profile: BookPolicy) -> Audience:
    """Who may receive a book row in any KN export."""
    if profile.export_policy == _PERMITTED:
        return "shared"
    if profile.export_policy == _OWNER_PRIVATE and profile.owner_export_approved:
        return "owner"
    return "none"
