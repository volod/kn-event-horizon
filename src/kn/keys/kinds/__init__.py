"""The reviewed list of KN kinds, one entry per content-keyed record type."""

from typing import Final

from kn.keys.kinds import evidence, exchange, intake, space, supply
from kn.keys.recipe import Recipe

RECIPES: Final[tuple[Recipe, ...]] = (
    *intake.KINDS,
    *evidence.KINDS,
    *supply.KINDS,
    *exchange.KINDS,
    *space.KINDS,
)
LOGICAL_FIELDS: Final = intake.LOGICAL_FIELDS

__all__ = ["LOGICAL_FIELDS", "RECIPES"]
