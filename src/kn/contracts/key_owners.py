"""Tell a key that a table derives for its own rows from a reference that the row holds."""

from collections.abc import Collection, Mapping

from kn.keys.kinds import RECIPES


def owned_keys(
    owner: str,
    keys: Mapping[str, Collection[str]],
    *,
    primary: tuple[str, ...],
    linked: Collection[str],
    unique: Collection[str],
) -> frozenset[str]:
    """The content and operation key columns of table `owner` that name its own rows.

    `keys` gives the kinds of each key column. A column with a foreign key refers to another row,
    even in the same table. Of the others, the primary key holds the table's kind. A second column
    of that kind is a reference that lacks its foreign key, unless a unique index makes it another
    name of the row.
    """
    derived = {item.label for item in RECIPES if item.table == owner}
    found: set[str] = set()
    for kind in derived:
        free = {name for name, kinds in keys.items() if set(kinds) == {kind}} - set(linked)
        row = free & set(primary) if len(primary) == 1 else set()
        found |= free & set(unique) | (row or (free if len(free) == 1 else set()))
    return frozenset(found)
