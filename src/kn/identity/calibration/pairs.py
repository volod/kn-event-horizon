"""Ground-truth pairs from authoritative identifiers and reviewer labels."""

from collections import defaultdict
from collections.abc import Iterable, Mapping

from kn.contracts.model import canonical
from kn.identity.calibration.model import Pair, PairSets, Sample
from kn.identity.issuers import identity_parts
from kn.identity.matching.scoring import Value, blocks, prepare
from kn.identity.model import without_kn_ids
from kn.identity.profiles import Profile

# Authoritative namespaces and the identity attributes that carry the same proof.
NAMESPACE_FIELDS: dict[str, tuple[str, ...]] = {
    "lei": ("organization.lei",),
    "organization.lei": ("organization.lei",),
    "organization.tax_id": ("organization.tax_id",),
    "tax_id": ("organization.tax_id",),
    "part.mpn": ("part.manufacturer", "part.mpn"),
    "offer.sku": ("offer.supplier", "offer.sku"),
    "variant.packaging": ("variant.part", "variant.packaging"),
    "variant.ordering_suffix": ("variant.part", "variant.ordering_suffix"),
    "document.uri": ("document.uri",),
    "document.sha256": ("document.sha256",),
}
# Without a blocking key that both records state, each record is compared with the next records in
# the order of their statements, and then of their listing, so a class without blocking keys still yields a bounded negative set.
UNBLOCKED_NEIGHBOURS = 4


def latest(samples: Iterable[Sample]) -> tuple[Sample, ...]:
    """The newest sample of each record; of samples observed together, the last one listed.

    The records keep the order in which they are first listed, which is the journal order. A record without a source version holds a fetch ID there, so the version text never decides.
    """
    chosen: dict[str, Sample] = {}
    for item in samples:
        previous = chosen.get(item.record_id)
        if previous is None or item.observed_at >= previous.observed_at:
            chosen[item.record_id] = item
    return tuple(chosen.values())


def mask_fields(profile: Profile, sample: Sample) -> frozenset[str]:
    fields = {item.field_id for item in profile.attributes if item.authority == "authoritative"}
    for key in sample.authoritative:
        fields.update(NAMESPACE_FIELDS.get(key.namespace, (key.namespace,)))
        if key.namespace in {item.field_id for item in profile.attributes}:
            fields.add(key.namespace)
    return frozenset(fields)


def masked_attributes(profile: Profile, sample: Sample) -> dict[str, str]:
    hidden = mask_fields(profile, sample)
    return {field: value for field, value in sample.attributes.items() if field not in hidden}


def masked_sample(profile: Profile, sample: Sample) -> Sample:
    return sample.model_copy(update={"attributes": masked_attributes(profile, sample)})


def pair_sets(samples: Iterable[Sample], profile: Profile) -> PairSets:
    rows = latest(item for item in samples if item.entity_class == profile.entity_class)
    labels = components(rows)
    masked = {item.record_id: masked_sample(profile, item) for item in rows}
    positive: list[Pair] = []
    negative: list[Pair] = []
    unknown = 0
    ordered = [masked[item.record_id] for item in rows]
    seen: set[tuple[str, str]] = set()
    for left, right in _positive_pairs(ordered, labels):
        pair = Pair(left=left, right=right, match=True)
        positive.append(pair)
        seen.add(_ordered(left.record_id, right.record_id))
    for left, right in _negative_candidates(profile, ordered, labels):
        key = _ordered(left.record_id, right.record_id)
        if key in seen:
            continue
        known = _known(left, right, labels)
        if known is False:
            negative.append(Pair(left=left, right=right, match=False))
            seen.add(key)
        elif known is None:
            unknown += 1
    return PairSets(positive=tuple(positive), negative=tuple(negative), unknown=unknown)


def _positive_pairs(rows: list[Sample], labels: Mapping[str, str]) -> list[tuple[Sample, Sample]]:
    groups: dict[str, list[Sample]] = defaultdict(list)
    for item in rows:
        groups[labels[item.record_id]].append(item)
    pairs: list[tuple[Sample, Sample]] = []
    for members in groups.values():
        for index, left in enumerate(members):
            for right in members[index + 1 :]:
                pairs.append((left, right))
    return pairs


def group_statements(rows: Iterable[Sample], labels: Mapping[str, str]) -> dict[str, str]:
    """What the records of each proven group state together, by record ID.

    Sampling reads these statements, because a record ID can hold a key, such as the KN ID or the
    digest in the record key of a package import. A KN ID that a record states is left out too.
    """
    groups: dict[str, list[str]] = defaultdict(list)
    held = [(item.record_id, labels.get(item.record_id, item.record_id), item) for item in rows]
    for _, label, item in held:
        groups[label].append(_statement(item))
    joined = {label: canonical(sorted(found)) for label, found in groups.items()}
    return {record_id: joined[label] for record_id, label, _ in held}


def _statement(sample: Sample) -> str:
    return canonical(
        [
            sample.record.source,
            sample.observed_at.isoformat(),
            sorted((name, without_kn_ids(value)) for name, value in sample.attributes.items()),
            sorted([without_kn_ids(part) for part in key.parts] for key in sample.authoritative),
        ]
    )


def _negative_candidates(
    profile: Profile, rows: list[Sample], labels: Mapping[str, str]
) -> list[tuple[Sample, Sample]]:
    prepared = {item.record_id: prepare(profile, item.attributes) for item in rows}
    buckets, remaining = _blocking_buckets(profile, rows, prepared)
    if remaining:
        return _blocked_pairs(profile, buckets, prepared)
    groups = group_statements(rows, labels)
    ordered = sorted(rows, key=lambda item: (_statement(item), groups[item.record_id]))
    return [
        (left, right)
        for index, left in enumerate(ordered)
        for right in ordered[index + 1 : index + 1 + UNBLOCKED_NEIGHBOURS]
    ]


def _blocking_buckets(
    profile: Profile, rows: list[Sample], prepared: dict[str, dict[str, Value]]
) -> tuple[dict[tuple[str, ...], list[Sample]], bool]:
    buckets: dict[tuple[str, ...], list[Sample]] = defaultdict(list)
    remaining = False
    for item in rows:
        values = prepared[item.record_id]
        for key in profile.blocking_keys:
            if all(field in values for field in key):
                remaining = True
                buckets[tuple(values[field].normalized for field in key)].append(item)
    return buckets, remaining


def _blocked_pairs(
    profile: Profile,
    buckets: dict[tuple[str, ...], list[Sample]],
    prepared: dict[str, dict[str, Value]],
) -> list[tuple[Sample, Sample]]:
    pairs: list[tuple[Sample, Sample]] = []
    for members in buckets.values():
        unique = {item.record_id: item for item in members}
        ordered = [unique[key] for key in sorted(unique)]
        for index, left in enumerate(ordered):
            for right in ordered[index + 1 :]:
                if blocks(profile, prepared[left.record_id], prepared[right.record_id]):
                    pairs.append((left, right))
    return pairs


def _ordered(left: str, right: str) -> tuple[str, str]:
    return (left, right) if left <= right else (right, left)


def components(rows: tuple[Sample, ...]) -> dict[str, str]:
    parent = {item.record_id: item.record_id for item in rows}

    def find(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def union(left: str, right: str) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    by_key: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    known = {item.record_id for item in rows}
    for item in rows:
        for key in item.authoritative:
            by_key[identity_parts(*key.parts)].append(item.record_id)
        if item.same_as in known:
            union(item.record_id, item.same_as)
    for members in by_key.values():
        first = members[0]
        for other in members[1:]:
            union(first, other)
    return {item.record_id: find(item.record_id) for item in rows}


def _known(left: Sample, right: Sample, labels: Mapping[str, str]) -> bool | None:
    if left.distinct_from == right.record_id or right.distinct_from == left.record_id:
        if labels[left.record_id] == labels[right.record_id]:
            return None
        return False
    if labels[left.record_id] == labels[right.record_id]:
        return True
    if left.authoritative and right.authoritative:
        return False
    return None
