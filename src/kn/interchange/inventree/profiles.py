"""Adapter profiles: what KN maps of one reviewed InvenTree API schema.

A profile names the API version and the schema digest it was reviewed against. `operations` limits
a schema comparison. `resources` maps the fields of those operations to the interchange contract,
and `losses` names what InvenTree cannot hold. `kn.interchange.inventree.profile_checks` proves that
the three agree with the snapshot and the contract.
"""

from pathlib import Path
from typing import Annotated

from pydantic import Field, ValidationError

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.interchange.evolution.facts_model import AdapterProfile, MappedOperation, SchemaSnapshot
from kn.interchange.inventree.mapping import ExcludedResource, Loss, ResourceMapping
from kn.interchange.ledger.model import FieldOwner

PROFILES = Path("interchange") / "inventree" / "profiles"


class InventreeProfile(AdapterProfile):
    """The mapped subset of one reviewed schema snapshot."""

    profile_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    api_version: Annotated[str, Field(pattern=r"^[0-9]+$")]
    schema_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    resources: tuple[ResourceMapping, ...] = ()
    excluded: tuple[ExcludedResource, ...] = ()
    losses: tuple[Loss, ...] = ()

    def covers(self, snapshot: SchemaSnapshot) -> bool:
        """Whether this profile was reviewed against exactly this schema."""
        return (self.api_version, self.schema_digest) == (snapshot.api_version, snapshot.digest)

    def resource(self, name: str) -> ResourceMapping | None:
        return next((item for item in self.resources if item.resource == name), None)

    def operation(self, resource: str, name: str) -> MappedOperation | None:
        return next(
            (
                item
                for item in self.operations
                if (item.resource, item.operation) == (resource, name)
            ),
            None,
        )

    @property
    def undeclared(self) -> tuple[str, ...]:
        """The mapped `resource.field` names that a schema diff cannot check."""
        return tuple(
            f"{resource.resource}.{item.native}"
            for resource in self.resources
            for item in resource.mappings
            if not item.declared
        )

    def field_owners(self, counterpart_id: str, rights: str) -> tuple[FieldOwner, ...]:
        """The default owner rows for the exchange ledger, one for each resource and field."""
        rows: dict[tuple[str, str], FieldOwner] = {}
        for resource in self.resources:
            if resource.class_id is None:
                continue
            owners = {item.field_id: item.owner for item in resource.fields}
            owners.update(dict.fromkeys((*resource.parameters, *resource.metadata), "kn"))
            for field_id, owner in owners.items():
                rows[resource.resource, field_id] = FieldOwner(
                    counterpart_id, resource.resource, resource.class_id, field_id, owner, rights
                )
        return tuple(rows[key] for key in sorted(rows))


def load_profile(path: Path) -> InventreeProfile:
    """Load one profile, which is stored under its ID."""
    try:
        profile = InventreeProfile.model_validate(read_document(path))
    except ValidationError as error:
        location = error.errors(include_input=False, include_url=False)[0]["loc"]
        raise ContractError(location, "profile", "use an InvenTree adapter profile") from None
    if profile.profile_id != path.stem:
        raise ContractError(("profile_id",), "profile", "name the file after the profile ID")
    return profile


def load_profiles(root: Path) -> tuple[InventreeProfile, ...]:
    """Every adapter profile of the project, in ID order."""
    return tuple(load_profile(path) for path in sorted((root / PROFILES).glob("*.yaml")))
