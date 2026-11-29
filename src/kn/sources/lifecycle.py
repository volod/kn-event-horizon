"""Parse reviewed registrations and replay source lifecycle decisions in file order."""

import re
from collections.abc import Set
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from kn.contracts.diagnostics import ContractError, Location
from kn.sources.validation import ReviewDocument, read_model

type State = Literal[
    "candidate",
    "investigating",
    "sampling_authorized",
    "approved",
    "enabled",
    "paused",
    "retired",
    "rejected",
]
type Priority = Literal["P0", "P1", "P2"]
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
type ReviewText = Annotated[
    str, StringConstraints(pattern=re.compile(r"\A(?=.*\S)[^\x00-\x1f\x7f-\x9f]+\Z"))
]

TRANSITIONS: dict[State, Set[State]] = {
    "candidate": {"investigating", "rejected", "retired"},
    "investigating": {"sampling_authorized", "approved", "rejected", "retired"},
    "sampling_authorized": {"investigating", "approved", "rejected", "retired"},
    "approved": {"enabled", "paused", "rejected", "retired"},
    "enabled": {"paused", "retired"},
    "paused": {"investigating", "approved", "enabled", "rejected", "retired"},
    "retired": set(),
    "rejected": set(),
}
SOURCE_ID = re.compile(r"[a-z][a-z0-9_]*:[A-Za-z0-9][A-Za-z0-9_.-]*")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
PROFILE_SUFFIXES = {".yaml", ".yml", ".json"}


class Review(ReviewDocument):
    approver: ReviewText
    reference: ReviewText
    date: str


class Registration(Review):
    source_id: str
    label: ReviewText
    priority: Priority
    cadence: ReviewText
    access_notes: dict[str, ReviewText] = Field(default_factory=dict)


class Decision(Review):
    source_id: str
    state: State
    reason: str | None = None
    profile: str | None = None


class Manifest(ReviewDocument):
    format: Literal["kn.source-catalogue.lifecycle.v1"]
    registrations: list[Registration]
    decisions: list[Decision]


type History = dict[str, list[tuple[Location, Decision]]]


def registry(path: Path, domain: str, proposals: Set[str]) -> tuple[list[Registration], History]:
    manifest = read_model(path, Manifest, (domain,))
    dates: dict[str, date] = {}
    for index, registration in enumerate(manifest.registrations):
        location = (domain, "registrations", index)
        source_id = registration.source_id
        if not SOURCE_ID.fullmatch(source_id) or source_id.partition(":")[0] != domain:
            raise ContractError((*location, "source_id"), "sourceId", "use an ID in this domain")
        if source_id in proposals or source_id in dates:
            raise ContractError((*location, "source_id"), "duplicate", "use a new catalogue ID")
        dates[source_id] = _date(registration.date, location)
    history: History = {}
    for index, decision in enumerate(manifest.decisions):
        location = (domain, "decisions", index)
        source_id = decision.source_id
        if source_id not in proposals and source_id not in dates:
            raise ContractError(
                (*location, "source_id"), "sourceId", "use a known ID in this domain"
            )
        previous = history.setdefault(source_id, [])
        state: State = previous[-1][1].state if previous else "candidate"
        reviewed_at = _date(decision.date, location)
        if reviewed_at < dates.get(source_id, date.min):
            raise ContractError((*location, "date"), "lifecycleDate", "keep reviews in date order")
        _transition(decision, state, location)
        dates[source_id] = reviewed_at
        previous.append((location, decision))
    return manifest.registrations, history


def _date(value: str, location: Location) -> date:
    if ISO_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ContractError((*location, "date"), "lifecycleDate", "use a calendar date YYYY-MM-DD")


def _transition(decision: Decision, state: State, location: Location) -> None:
    if decision.state not in TRANSITIONS[state]:
        raise ContractError(
            (*location, "state"),
            "lifecycleTransition",
            "use an allowed transition from the prior state",
        )
    if decision.state == "rejected" and (decision.reason is None or not decision.reason.strip()):
        raise ContractError((*location, "reason"), "rejectionReason", "record the rejection reason")
    if decision.reason is not None and (
        not decision.reason.strip() or _CONTROL.search(decision.reason)
    ):
        raise ContractError(
            (*location, "reason"), "lifecycleReason", "record a nonempty single-line reason"
        )
    if decision.state == "enabled":
        _profile_path(decision.profile, location)
    elif decision.profile is not None:
        raise ContractError(
            (*location, "profile"), "lifecycleProfile", "supply a profile only for enablement"
        )


def _profile_path(value: str | None, location: Location) -> None:
    if value is not None:
        path = PurePosixPath(value)
        if (
            not path.is_absolute()
            and all(part not in {"", ".", ".."} for part in value.split("/"))
            and path.suffix in PROFILE_SUFFIXES
            and re.fullmatch(r"[!-~]+", value)
            and "\\" not in value
        ):
            return
    raise ContractError(
        (*location, "profile"),
        "lifecycleProfile",
        "use a checkout-relative crawler YAML or JSON path",
    )
