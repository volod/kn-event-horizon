"""Update-policy and ranking formats that canonical selection reads and records.

The `kn.updatePolicy` field extension declares a policy; its canonical digest is stored on each
fact version. `Criteria` is the recorded form of a candidate's ranking inputs, for the winner,
the runner-up and every evaluated claim. `kn.evidence.selection` applies them.
"""

from typing import Annotated, Literal, get_args

from pydantic import ConfigDict, Field

from kn.contracts.model import ExactDecimal
from kn.evidence.vocabulary import EvidenceClass, Mode
from kn.review.model import Frozen, Instant, Text, digest
from kn.sources.ranks import Rank

# Highest first, in the order the vocabularies declare. Repetition never adds rank.
RANK_ORDER: tuple[Rank, ...] = get_args(Rank.__value__)
EVIDENCE_ORDER: tuple[EvidenceClass, ...] = get_args(EvidenceClass.__value__)
type PriorityCriterion = Literal["source_rank", "evidence_class", "data_time"]


class UpdatePolicy(Frozen):
    """The `kn.updatePolicy` declaration of one field, read with its contract names."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    mode: Mode
    priority_criteria: tuple[PriorityCriterion, ...] = Field(alias="priorityCriteria")
    minimum_source_rank: Rank = Field(alias="minimumSourceRank")
    minimum_evidence_class: EvidenceClass = Field(alias="minimumEvidenceClass")
    time_basis: Literal["valid_from", "published", "observed"] = Field(alias="timeBasis")
    value_tolerance: Annotated[ExactDecimal, Field(ge=0)] = Field(alias="valueTolerance")
    freshness_seconds: Annotated[int, Field(ge=0)] = Field(alias="freshnessSeconds")
    empty_value_handling: Literal["review", "allow_clear"] = Field(alias="emptyValueHandling")
    # Rule 6: ownership, contracts, availability and performance need primary evidence or review.
    high_impact: bool = Field(default=False, alias="highImpact")

    @property
    def digest(self) -> str:
        """The `policy_digest` of facts selected under this declaration."""
        return digest(self.model_dump(mode="json", by_alias=True))


class Criteria(Frozen):
    """Recorded ranking inputs of one candidate; data time uses the policy's time basis."""

    source_id: Text
    source_rank: Rank
    evidence_class: EvidenceClass
    data_time: Instant | None = None
