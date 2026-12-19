"""Reviewed analyst crosswalks from an instance category to a KN classification concept.

No mapping is inferred from a name. An instance with no reviewed file classifies nothing.
"""

from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, ValidationError, model_validator

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.review.model import Frozen, Text

CROSSWALKS = Path("interchange") / "inventree" / "crosswalks.yaml"
FORMAT = "kn.inventree.crosswalks.v1"


class Crosswalk(Frozen):
    """One reviewed mapping of a native category path to a KN concept."""

    instance: Text
    pathstring: Text
    target_id: Text
    method: Text
    review_reference: Text


class CrosswalkFile(Frozen):
    format: Annotated[str, Field(pattern=r"^kn\.inventree\.crosswalks\.v1$")]
    crosswalks: tuple[Crosswalk, ...] = ()

    @model_validator(mode="after")
    def one_row_per_category(self) -> Self:
        keys = [(item.instance, item.pathstring) for item in self.crosswalks]
        if len(keys) != len(set(keys)):
            raise ValueError("a category has more than one reviewed crosswalk")
        return self


def load_crosswalks(root: Path, instance_id: str) -> tuple[Crosswalk, ...]:
    """The reviewed crosswalks of one instance, in file order."""
    path = root / CROSSWALKS
    if not path.is_file():
        return ()
    try:
        document = CrosswalkFile.model_validate(read_document(path))
    except ValidationError as error:
        location = error.errors(include_input=False, include_url=False)[0]["loc"]
        raise ContractError(
            location, "crosswalk", "use a reviewed InvenTree crosswalk file"
        ) from None
    return tuple(item for item in document.crosswalks if item.instance == instance_id)
