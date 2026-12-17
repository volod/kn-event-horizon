"""Adapter profiles: the operations, fields and filters of InvenTree that KN maps.

A profile names the API version and the schema digest it was reviewed against.
"""

from pathlib import Path
from typing import Annotated

from pydantic import Field, ValidationError

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.interchange.evolution.facts_model import AdapterProfile, SchemaSnapshot

PROFILES = Path("interchange") / "inventree" / "profiles"


class InventreeProfile(AdapterProfile):
    """The mapped subset of one reviewed schema snapshot."""

    profile_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    api_version: Annotated[str, Field(pattern=r"^[0-9]+$")]
    schema_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

    def covers(self, snapshot: SchemaSnapshot) -> bool:
        """Whether this profile was reviewed against exactly this schema."""
        return (self.api_version, self.schema_digest) == (snapshot.api_version, snapshot.digest)


def load_profile(path: Path) -> InventreeProfile:
    """Load one profile, which is stored under its ID."""
    try:
        profile = InventreeProfile.model_validate(read_document(path))
    except ValidationError:
        raise ContractError((), "profile", "use an InvenTree adapter profile") from None
    if profile.profile_id != path.stem:
        raise ContractError(("profile_id",), "profile", "name the file after the profile ID")
    return profile


def load_profiles(root: Path) -> tuple[InventreeProfile, ...]:
    """Every adapter profile of the project, in ID order."""
    return tuple(load_profile(path) for path in sorted((root / PROFILES).glob("*.yaml")))
