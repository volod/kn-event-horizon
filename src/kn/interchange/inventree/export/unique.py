"""The one place that InvenTree has for a template name, and for a parameter of a template and object.

InvenTree refuses a second template whose name differs at most in case, and a second parameter of one
template on one object. A plan therefore gives each place to one reading and blocks the others. The
reading that has the place keeps it. An object without a binding may be the one that a stopped create
of KN made: then the create stays in the plan, and apply finds and binds that object.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from kn.interchange.inventree.export.choose import PARAMETER
from kn.interchange.inventree.export.grouping import order_key
from kn.interchange.inventree.export.model import (
    NAME_TAKEN,
    OWNER_VALUE,
    PLACE_TAKEN,
    TOO_LONG,
)
from kn.interchange.inventree.export.parameters import FIELD, NAME, RAW, TEMPLATE, UNIT
from kn.interchange.inventree.export.shapes import Group, Link, Remote
from kn.interchange.ledger.model import Binding

type Key = tuple[str, str, str]

_QUALIFIER, _CONDITIONS = "parameter.qualifier", "parameter.conditions"
# InvenTree shows the value alone. A limit that is read as a value misleads the most.
_LIMITS = {"recommended_operating": 1, "absolute_maximum": 2}
# The most characters that InvenTree 1.7.6 takes.
_LENGTHS = {NAME: 100, UNIT: 25, RAW: 500}


@dataclass(frozen=True, slots=True)
class Held:
    """The templates and parameters that InvenTree has, and which creates may have made one."""

    names: Mapping[str, tuple[Remote, ...]]
    parameters: Mapping[tuple[str, Link], Remote]
    # The counterpart key of each bound template that is there, by its series.
    templates: Mapping[str, str]
    bound: frozenset[tuple[str, str]]
    # Bound to an object that is gone, or with a started create: apply looks for the object first.
    resumed: frozenset[Key]

    @classmethod
    def of(
        cls, remotes: Iterable[Remote], bound: Mapping[Key, Binding], started: Collection[Key]
    ) -> "Held":
        names: dict[str, list[Remote]] = defaultdict(list)
        parameters: dict[tuple[str, Link], Remote] = {}
        there = set()
        for item in remotes:
            there.add((item.resource, item.key))
            template = item.links.get(FIELD)
            if item.resource == TEMPLATE:
                names[_folded(item.values.get(NAME))].append(item)
            elif item.resource == PARAMETER and template and item.subject:
                parameters[template.key, item.subject] = item
        active = {key: (key[0], row.counterpart_key) for key, row in bound.items()}
        gone = {key for key, target in active.items() if target not in there}
        return cls(
            {name: tuple(found) for name, found in names.items()},
            parameters,
            {
                key[2]: target[1]
                for key, target in active.items()
                if key[0] == TEMPLATE and key not in gone
            },
            frozenset(active.values()),
            frozenset({*started, *gone}),
        )


@dataclass(slots=True)
class Places:
    """The places that one build of a plan gives away."""

    held: Held
    # The counterpart key of each object that InvenTree has, by resource and KN ID.
    owners: dict[tuple[str, str], str]
    # The templates that an earlier build could not create, with the reason.
    refused: Mapping[str, str]
    # Those that this build could not create.
    found: dict[str, str] = field(default_factory=dict)
    _names: set[str] = field(default_factory=set)
    _taken: set[Key] = field(default_factory=set)
    _series: set[Key] = field(default_factory=set)

    def parameter(self, group: Group, remote: Remote | None) -> str | None:
        """Why this reading has no place, or none. `remote` is the parameter that it is bound to."""
        key = (group.resource, group.kn_id, group.series)
        if key in self._series:
            return PLACE_TAKEN
        if remote is not None:
            return None
        if (reason := self.refused.get(group.template) or _too_long(group, RAW)) is not None:
            return reason
        if (group.template, group.subject_resource, group.kn_id) in self._taken:
            return PLACE_TAKEN
        there = self._there(group)
        if there is None:
            return None
        if (there.resource, there.key) in self.held.bound:
            return PLACE_TAKEN
        return None if key in self.held.resumed else OWNER_VALUE

    def take(self, group: Group, remote: Remote | None) -> None:
        """The reading has its place: nothing else in this plan gets it."""
        self._series.add((group.resource, group.kn_id, group.series))
        if remote is None:
            self._taken.add((group.template, group.subject_resource, group.kn_id))

    def template(self, group: Group, model_type: object) -> bool:
        """Whether InvenTree takes this new template. If not, the next build blocks its readings."""
        name = _folded(_text(group, NAME))
        reason = _too_long(group, NAME) or _too_long(group, UNIT)
        if reason is None and (name in self._names or not self._free(group, name, model_type)):
            reason = NAME_TAKEN
        if reason is not None:
            self.found[group.series] = reason
            return False
        self._names.add(name)
        return True

    def _free(self, group: Group, name: str, model_type: object) -> bool:
        """No template has the name, or only the one that a create of KN may have made.

        That one is not bound: the series of a template follows from its name, so its binding would be
        the one of this group."""
        there = self.held.names.get(name, ())
        if not there:
            return True
        return (
            (TEMPLATE, "", group.series) in self.held.resumed
            and len(there) == 1
            and _same(group, model_type, there[0])
        )

    def _there(self, group: Group) -> Remote | None:
        """The parameter that InvenTree has for the template and the object of this reading."""
        owner = self.owners.get((group.subject_resource, group.kn_id))
        template = self.held.templates.get(group.template)
        if template is None:
            named = self.held.names.get(_folded(template_name(group)), ())
            template = named[0].key if named else None
        if owner is None or template is None:
            return None
        return self.held.parameters.get((template, Link(group.subject_resource, owner)))


def by_preference(groups: Iterable[Group], holding: Collection[Key]) -> tuple[Group, ...]:
    """The groups in their order, with the reading first that gets the one place of a parameter.

    `holding` are the bound objects and the started creates. Then a value goes before a range and a
    range before an absolute limit, and a reading without conditions before one with them. The series
    decides the rest: it does not change with the value.
    """

    def order(group: Group) -> tuple[object, ...]:
        rank, kn_id, series, resource = order_key(group.resource, group.kn_id, group.series)
        if resource != PARAMETER:
            return (rank, kn_id)
        stated = {item.field_id: item.value for item in group.fields}
        return (
            rank,
            kn_id,
            (resource, kn_id, series) not in holding,
            _LIMITS.get(str(stated.get(_QUALIFIER)), 0),
            bool(stated.get(_CONDITIONS)),
            series,
            # A field of the object names its series itself, and goes before an observation of it.
            not any(item.series for item in group.fields),
        )

    return tuple(sorted(groups, key=order))


def template_name(group: Group) -> str:
    """The name that the template of a parameter has in InvenTree."""
    named = (str(item.value) for item in group.template_fields if item.field_id == NAME)
    return next(named, group.template)


def _same(group: Group, model_type: object, remote: Remote) -> bool:
    """The template is the one that this create makes: apply finds it by these values."""
    return (
        remote.values.get(NAME) == _text(group, NAME)
        and str(remote.values.get(UNIT) or "") == _text(group, UNIT)
        and remote.once.get("model_type") == model_type
        and not remote.once.get("checkbox")
        and not remote.once.get("choices")
    )


def _too_long(group: Group, field_id: str) -> str | None:
    return TOO_LONG + field_id if len(_text(group, field_id)) > _LENGTHS[field_id] else None


def _text(group: Group, field_id: str) -> str:
    """The text as InvenTree stores it, without the space around it."""
    found = (item.value for item in group.fields if item.field_id == field_id)
    return str(next(found, None) or "").strip()


def _folded(name: object) -> str:
    """One form for all names that InvenTree may take for equal. The database compares upper case, so
    this also joins a few names that it would tell apart."""
    return str(name or "").strip().upper().casefold()
