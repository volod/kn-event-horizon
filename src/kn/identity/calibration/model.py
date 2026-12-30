"""Calibration samples, pair sets, and per-class reports."""

from datetime import datetime
from typing import Self

from pydantic import Field, model_validator

from kn.identity.matching.observe import Key
from kn.identity.model import SourceKey
from kn.instants import read
from kn.review.model import Frozen, Instant, Text

MIN_HELD_OUT_POSITIVES = 200
MIN_LINK_PRECISION = 0.99
FOLD_COUNT = 5
BAND_COUNT = 10
LAPLACE = 1.0
CHANCE_MIN = 1e-6
CHANCE_MAX = 1 - 1e-6


class Sample(Frozen):
    entity_class: Text
    record: SourceKey
    version: Text
    observed_at: Instant
    attributes: dict[str, str] = Field(default_factory=dict)
    authoritative: tuple[Key, ...] = ()
    same_as: Text | None = None
    distinct_from: Text | None = None

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        if any(not key or not value for key, value in self.attributes.items()):
            raise ValueError("sample attributes need a field ID and a value")
        return self

    @property
    def record_id(self) -> str:
        return f"{self.record.source}|{self.record.key}"

    def as_json(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "entity_class": self.entity_class,
            "record": self.record.model_dump(mode="json"),
            "version": self.version,
            "observed_at": self.observed_at.isoformat(),
            "attributes": dict(sorted(self.attributes.items())),
            "authoritative": [key.model_dump(mode="json") for key in self.authoritative],
        }
        if self.same_as is not None:
            payload["same_as"] = self.same_as
        if self.distinct_from is not None:
            payload["distinct_from"] = self.distinct_from
        return payload


class Pair(Frozen):
    left: Sample
    right: Sample
    match: bool


class PairSets(Frozen):
    positive: tuple[Pair, ...]
    negative: tuple[Pair, ...]
    unknown: int = 0


class ThresholdScore(Frozen):
    precision: float
    recall: float
    predicted: int
    positives: int


class Band(Frozen):
    lower: float
    upper: float
    count: int
    mean_probability: float
    match_rate: float
    error: float


class ClassReport(Frozen):
    entity_class: str
    records: int
    positive_pairs: int
    negative_pairs: int
    held_out_positive_pairs: int
    review: ThresholdScore
    link: ThresholdScore
    auto_link_precision: float
    auto_link_recall: float
    expected_calibration_error: float
    bands: tuple[Band, ...]
    gate: str
    reason: str
    fitted_auto_link_precision: float | None = None
    fitted_auto_link_recall: float | None = None

    def as_json(self) -> dict[str, object]:
        return self.model_dump(mode="json")


def parse_instant(value: str) -> datetime:
    parsed = read(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("sample time needs an explicit UTC offset")
    return parsed
