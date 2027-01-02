"""The reviewed vendor list and the rules that its terms impose."""

from importlib.resources import files
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

QUERY_FIELD = "{query}"
Https = Annotated[str, StringConstraints(pattern=r"^https://[a-z0-9.-]+/[!-~]*$")]
DeviceClass = Literal[
    "mcu", "processor", "power", "sensor", "image", "rf", "security", "foundry", "tools"
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Terms(_Model):
    uri: Https
    # `quoted`: the page did not open for a program, and a search result or page reader quoted it.
    basis: Literal["read", "quoted"]


class Search(_Model):
    url: Https
    address: Literal["confirmed", "unconfirmed"]

    @model_validator(mode="after")
    def _one_query(self) -> Self:
        if self.url.count(QUERY_FIELD) != 1 or not self.url.endswith("=" + QUERY_FIELD):
            raise ValueError("a search address ends with one query value")
        return self


class Vendor(_Model):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]*$")]
    name: str
    kind: Literal["manufacturer", "service", "distributor", "directory"]
    source_ids: tuple[str, ...]
    aliases: tuple[str, ...]
    families: tuple[str, ...]
    classes: Annotated[tuple[DeviceClass, ...], Field(min_length=1)]
    exact_part_only: bool = False
    home: Https
    links: Literal["allowed", "home_only"]
    search: Search | None = None
    terms: Terms

    @model_validator(mode="after")
    def _permitted_link(self) -> Self:
        if self.links == "home_only" and self.search is not None:
            raise ValueError("the terms permit links to the home page only")
        return self


class VendorList(_Model):
    format: Literal["kn.vendor-search.v1"]
    approver: str
    reference: str
    date: str
    vendors: Annotated[tuple[Vendor, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique(self) -> Self:
        if len({vendor.id for vendor in self.vendors}) != len(self.vendors):
            raise ValueError("vendor IDs repeat")
        return self


def load_vendors() -> VendorList:
    """Read the packaged vendor list."""
    source = files("kn.supply.vendor_search") / "resources" / "vendors.yaml"
    return VendorList.model_validate(yaml.safe_load(source.read_text(encoding="ascii")))
