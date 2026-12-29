"""Parse archived pages, map each record and apply the declared quality rules.

The whole batch is mapped and assessed before anything loads. A record with problems is
quarantined; a listed batch-stop condition raises `BatchStop`. A later page that cannot be read
ends the batch after the pages before it, which load as a partial result.
"""

import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace

from kn.archive.model import Metadata
from kn.engine.adapter import Parser, Snapshot
from kn.engine.mapping.model import Context, InvalidRecord, MappedRecord, NativeRecord, Problem
from kn.engine.mapping.records import map_record
from kn.engine.mapping.rules import MappingRules
from kn.engine.outcomes import RunFailure
from kn.engine.profile import MappingProfile
from kn.engine.quality.report import BatchStop, QualityReport
from kn.engine.quality.rules import QualityRules
from kn.evidence.values import ConceptValue, NumberValue
from kn.identity.model import SourceKey
from kn.identity.profiles import Profile
from kn.identity.tracking.blanks import Citation
from kn.identity.tracking.delivery import Delivery, Reading

_LOG = logging.getLogger("kn.engine.mapping")
PAGINATION_INCOMPLETE = "pagination_incomplete"
type CiteRow = Callable[[NativeRecord, Metadata], Citation | tuple[Problem, ...]]


@dataclass(frozen=True, slots=True)
class Page:
    capture: Metadata
    payload: bytes
    cite: CiteRow | None = None


@dataclass(slots=True)
class MappedBatch:
    groups: list[tuple[Profile, list[MappedRecord]]] = field(default_factory=list)
    report: QualityReport = field(default_factory=QualityReport)
    # Why the listing ended before its last page; its pages before still load.
    failure: RunFailure | None = None

    @property
    def records(self) -> int:
        return sum(len(records) for _, records in self.groups)


def map_pages(
    profile: MappingProfile,
    parse: Parser,
    pages: Sequence[Page],
    failure: RunFailure | None = None,
) -> MappedBatch:
    batch = MappedBatch(failure=failure)
    try:
        return _map(batch, profile, parse, pages)
    except BatchStop as stop:
        batch.report.stop = stop.condition
        stop.report = batch.report
        raise


def _map(
    batch: MappedBatch, profile: MappingProfile, parse: Parser, pages: Sequence[Page]
) -> MappedBatch:
    rules, quality = profile.mapping, profile.quality
    assert rules is not None and quality is not None
    profiles: dict[str, Profile] = {}
    mapped: list[MappedRecord] = []
    keys: list[SourceKey] = []
    for number, page in enumerate(pages):
        try:
            snapshot = parse(page.payload)
        except RunFailure as error:
            if number == 0 or page.cite is not None or error.code == "schema_drift":
                raise
            batch.failure = error
            break
        profiles = _page_profiles(profile, snapshot, profiles)
        context = Context(profile.stream.source_id, page.capture, profile.schema_fingerprint)
        for row in snapshot.records:
            key = _record(batch, rules, quality, context, row, mapped, page.cite)
            if key is not None:
                keys.append(key)
    if batch.failure is not None:
        batch.report.note(PAGINATION_INCOMPLETE)
    if len(set(keys)) != len(keys):
        raise BatchStop("integrity_lost")
    batch.report.assess(quality, complete=batch.failure is None)
    _group(batch, rules, profiles, mapped)
    _count(batch.report, rules, mapped)
    return batch


def _page_profiles(
    profile: MappingProfile, snapshot: Snapshot, previous: dict[str, Profile]
) -> dict[str, Profile]:
    """Every page states the reviewed schema and the same identity profiles."""
    if snapshot.schema_fingerprint != profile.schema_fingerprint:
        raise BatchStop("schema_drift")
    found = {item.entity_class: item for item in (snapshot.identity_profile, *snapshot.profiles)}
    if previous and found != previous:
        raise BatchStop("integrity_lost")
    return found


def _record(
    batch: MappedBatch,
    rules: MappingRules,
    quality: QualityRules,
    context: Context,
    row: NativeRecord,
    mapped: list[MappedRecord],
    cite: CiteRow | None,
) -> SourceKey | None:
    batch.report.records += 1
    if not row.locator.startswith("/"):
        raise BatchStop("integrity_lost")
    problems: list[Problem] = quality.check(row.fields)
    if cite is not None:
        citation = cite(row, context.capture)
        if isinstance(citation, tuple):
            problems.extend(citation)
        else:
            context = replace(context, citation=citation)
    result = map_record(rules, context, row)
    if isinstance(result, InvalidRecord):
        problems.extend(result.problems)
        key = result.record
    else:
        key = result.delivery.record
        if not problems:
            mapped.append(result)
    if problems:
        batch.report.quarantine(row.locator, context.capture.record_id, tuple(problems))
    return key


def _group(
    batch: MappedBatch,
    rules: MappingRules,
    profiles: dict[str, Profile],
    mapped: list[MappedRecord],
) -> None:
    default = next(iter(profiles.values()), None)
    by_class: dict[str, list[MappedRecord]] = {}
    for item in mapped:
        entity_class = item.entity_class or (default.entity_class if default else "")
        by_class.setdefault(entity_class, []).append(item)
    for entity_class, records in by_class.items():
        identity = profiles.get(entity_class)
        if identity is None or not _attributes_match(rules, identity):
            raise RunFailure("integrity_lost", "blocked")
        batch.groups.append((identity, records))


def _attributes_match(rules: MappingRules, identity: Profile) -> bool:
    """Mapped identity attributes are the profile's own, with its normalizer and comparator."""
    declared = {
        item.field_id: (item.normalizer, item.comparator, item.authority)
        for item in identity.attributes
    }
    return all(
        declared.get(rule.field_id) == (rule.normalizer, rule.comparator, rule.authority)
        for rule in rules.attributes
    )


def _readings(delivery: Delivery) -> Iterator[tuple[str, Reading]]:
    for statement in delivery.statements:
        yield statement.field_id, statement
    for stated in delivery.sets:
        for member in stated.items:
            yield stated.field_id, member


def _count(report: QualityReport, rules: MappingRules, mapped: list[MappedRecord]) -> None:
    """Conversions and concept mapping types are logged per batch with their counts."""
    coded = {rule.field_id: rule.native for rule in rules.fields if rule.kind == "concept"}
    for item in mapped:
        for field_id, reading in _readings(item.delivery):
            value = reading.value
            if isinstance(value, NumberValue) and value.conversion_rule is not None:
                report.conversions[value.conversion_rule] += 1
            elif isinstance(value, ConceptValue) and field_id in coded:
                key = (coded[field_id], reading.original_value or "")
                report.concept_mappings[rules.mapping_types[key]] += 1
    if report.conversions or report.concept_mappings:
        _LOG.info(
            "mapped %d records: conversions %s, concept mappings %s",
            len(mapped),
            dict(sorted(report.conversions.items())),
            dict(sorted(report.concept_mappings.items())),
        )
