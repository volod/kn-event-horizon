"""Export profiles: whether a plan may create the owner's parts and categories."""

from pathlib import Path
from typing import Annotated

from pydantic import Field, ValidationError

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.review.model import Frozen

EXPORTS = Path("interchange") / "inventree" / "exports"
_ID = r"^[a-z0-9][a-z0-9-]*$"


class ExportProfile(Frozen):
    """One named export profile. Both flags are off unless the file says otherwise."""

    profile_id: Annotated[str, Field(pattern=_ID)]
    create_parts: bool = False
    create_categories: bool = False


def load_export_profile(root: Path, profile_id: str) -> ExportProfile:
    """Load `interchange/inventree/exports/<id>.yaml`. The file name is the profile ID."""
    path = root / EXPORTS / f"{profile_id}.yaml"
    if path.parent != root / EXPORTS or not path.is_file():
        raise ContractError(("export_profile",), "profile", f"no export profile {profile_id}")
    try:
        profile = ExportProfile.model_validate(read_document(path))
    except ValidationError as error:
        location = error.errors(include_input=False, include_url=False)[0]["loc"]
        raise ContractError(location, "profile", "use an InvenTree export profile") from None
    if profile.profile_id != profile_id:
        raise ContractError(("profile_id",), "profile", "name the file after the profile ID")
    return profile
