"""Durable evidence for ordered, individually observable single-target steps."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from appdesk.domain.identity import TargetStamp
from appdesk.domain.operations import ApprovedPlan, Effect, Outcome, Receipt, Terminal


class Phase(StrEnum):
    REVIEWED = "reviewed"
    DISPATCH_PENDING = "dispatch_pending"
    ACCEPTED = "accepted"
    RECONCILING = "reconciling"
    UNRESOLVED = "unresolved"
    CLOSED = "closed"


class Verification(StrEnum):
    VERIFIED = "verified"
    NOT_STARTED = "not_started"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class ReviewStep:
    approved: ApprovedPlan
    binding: str


@dataclass(frozen=True, slots=True)
class JournalStep:
    """Recovery evidence only. A durable record cannot restore live consent."""

    operation_id: str
    step_no: int
    phase: Phase
    generation: int
    actor: str
    action: str
    binding: str
    revision: str
    target: TargetStamp
    desired_content: str
    effects: tuple[Effect, ...]
    optional_data: tuple[Effect, ...]
    receipt: Receipt | None


@dataclass(frozen=True, slots=True)
class Transition:
    phase: Phase
    receipt: Receipt | None = None
    result: Terminal | None = None
    verification: Verification | None = None


class JournalConflict(RuntimeError):
    """The stored step cannot make the requested transition."""


class Journal(Protocol):
    def save_review(self, steps: tuple[ReviewStep, ...], *, approved_utc: datetime) -> None: ...
    def advance(self, step: JournalStep, expected_phase: Phase, result: Transition) -> None: ...
    def load_unfinished(self) -> tuple[JournalStep, ...]: ...


@dataclass(frozen=True, slots=True)
class ActivityEntry:
    """Display projection. Excludes credentials, raw effects and native handles."""

    operation_id: str
    step_no: int
    action: str
    target: str
    provider: str
    architecture: str
    updated: datetime
    phase: Phase
    outcome: Outcome | None
    verification: Verification | None
    activation_pending: bool
    restart_required: bool
    has_receipt: bool
