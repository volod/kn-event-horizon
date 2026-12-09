"""Offer time series with freshness labels.

Readings never overwrite each other. Within one series (an offer's price break, stock kind or
lead time) the newest reading known at the as-of time is the candidate. It is `current` while its
age is within the freshness threshold and `stale` past it, with its age, never current. Older
readings are `superseded`. The threshold is the source's own, as its monitoring schedule declares
it, or else the field's `kn.updatePolicy` freshness in the supply contract.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Literal

from kn.review.model import Frozen, utc
from kn.supply.contract import policies, supply_contract
from kn.supply.observations import LeadTime, PriceBreak, SeriesRow, StockReading

type Freshness = Literal["current", "stale", "superseded"]
# The field whose selection policy declares each series' default freshness threshold.
POLICY_FIELDS: Mapping[type[SeriesRow], str] = {
    PriceBreak: "price.unit_price",
    StockReading: "stock.quantity",
    LeadTime: "leadtime.factory_days",
}


class Labelled(Frozen):
    reading: SeriesRow
    label: Freshness
    age_seconds: int


def default_freshness(kind: type[SeriesRow]) -> int:
    """Seconds a reading of this kind stays current under the contract's selection policy."""
    return policies(supply_contract())[POLICY_FIELDS[kind]].freshness_seconds


def label(
    readings: Iterable[SeriesRow],
    as_of: datetime,
    thresholds: Mapping[str, int] | None = None,
) -> tuple[Labelled, ...]:
    """Every reading KN knew and the source had observed at `as_of`, oldest first, labelled."""
    moment = utc(as_of)
    series: dict[tuple[object, ...], list[SeriesRow]] = defaultdict(list)
    for reading in readings:
        if reading.observed_at <= moment and reading.recorded_at <= moment:
            series[reading.series_key()].append(reading)
    labelled: list[Labelled] = []
    for rows in series.values():
        rows.sort(key=lambda row: (row.observed_at, row.key))
        newest = rows[-1]
        for row in rows:
            age = int((moment - row.observed_at).total_seconds())
            threshold = (thresholds or {}).get(row.source_id, default_freshness(type(row)))
            state: Freshness = (
                "superseded" if row is not newest else "current" if age <= threshold else "stale"
            )
            labelled.append(Labelled(reading=row, label=state, age_seconds=age))
    labelled.sort(key=lambda item: (item.reading.observed_at, item.reading.key))
    return tuple(labelled)
