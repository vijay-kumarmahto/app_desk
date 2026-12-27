"""Single-target review values and transaction evidence. No native execution."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from .identity import TargetStamp


def _text(value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected nonblank text")


def _time(value: float) -> None:
    if type(value) not in (int, float) or not isfinite(value) or value < 0:
        raise ValueError("expected finite nonnegative monotonic seconds")


@dataclass(frozen=True, slots=True)
class Intent:
    operation_id: str
    actor: str
    action: str
    target: TargetStamp

    def __post_init__(self):
        for value in (self.operation_id, self.actor, self.action):
            _text(value)
        if not isinstance(self.target, TargetStamp):
            raise TypeError("one target stamp required")

    @property
    def environment(self) -> str:
        return self.target.key.partition.environment


class EffectKind(Enum):
    PACKAGE = "package"
    DEPENDENCY = "dependency"
    REMOVAL = "removal"
    DATA = "data"
    PERMISSION = "permission"


@dataclass(frozen=True, slots=True)
class Effect:
    """Exact resolved change, including the affected resource and desired state."""

    kind: EffectKind
    resource: str
    change: str

    def __post_init__(self):
        if not isinstance(self.kind, EffectKind):
            raise TypeError("invalid effect kind")
        _text(self.resource)
        _text(self.change)


class Enforcement(Enum):
    PREVIEW_ONLY = "preview only"
    NATIVE_GUARD = "native guard"


@dataclass(frozen=True, slots=True)
class Plan:
    intent: Intent
    revision: str
    content_id: str
    effects: tuple[Effect, ...]
    authorization: tuple[str, ...]
    enforcement: Enforcement
    expires_at: float
    optional_data: tuple[Effect, ...] = ()

    def __post_init__(self):
        if not isinstance(self.intent, Intent) or not isinstance(self.enforcement, Enforcement):
            raise TypeError("invalid intent or enforcement")
        _text(self.revision)
        _text(self.content_id)
        _time(self.expires_at)
        for items in (self.effects, self.optional_data, self.authorization):
            if not isinstance(items, tuple):
                raise TypeError("plan collections must be tuples")
        if not self.effects:
            raise ValueError("a plan requires at least one effect")
        for effect in self.effects + self.optional_data:
            if not isinstance(effect, Effect):
                raise TypeError("invalid effect")
        if any(effect.kind is not EffectKind.DATA for effect in self.optional_data):
            raise ValueError("only data effects can be optional")
        for need in self.authorization:
            _text(need)


@dataclass(frozen=True, slots=True)
class ApprovedPlan:
    """Live consent only. Supply a fresh session ID on every process start."""

    plan: Plan
    session_id: str
    approved_at: float

    def __post_init__(self):
        if not isinstance(self.plan, Plan):
            raise TypeError("expected a reviewed plan")
        _text(self.session_id)
        _time(self.approved_at)
        if self.plan.enforcement is Enforcement.PREVIEW_ONLY:
            raise ValueError("preview cannot be approved")
        if self.approved_at >= self.plan.expires_at:
            raise ValueError("review expired")

    def valid_for(self, current: Plan, *, session_id: str, now: float) -> bool:
        """Compare against freshly resolved state before submission, including after waits."""
        _time(now)
        return (self.session_id == session_id and self.plan == current
                and self.approved_at <= now < self.plan.expires_at)


@dataclass(frozen=True, slots=True)
class Block:
    reason: str

    def __post_init__(self):
        _text(self.reason)


@dataclass(frozen=True, slots=True)
class Rejected:
    """Provider proved rejection before any effect."""

    reason: str

    def __post_init__(self):
        _text(self.reason)


@dataclass(frozen=True, slots=True)
class Uncertain:
    """Delivery may have occurred. Reconcile without replay."""

    reason: str

    def __post_init__(self):
        _text(self.reason)


@dataclass(frozen=True, slots=True)
class Receipt:
    operation_id: str
    binding: str
    handle: str

    def __post_init__(self):
        for value in (self.operation_id, self.binding, self.handle):
            _text(value)


class Outcome(Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class Terminal:
    """Native execution result alone does not prove the postcondition."""

    outcome: Outcome
    activation_pending: bool = False
    restart_required: bool = False

    def __post_init__(self):
        if not isinstance(self.outcome, Outcome):
            raise TypeError("invalid outcome")
        if type(self.activation_pending) is not bool or type(self.restart_required) is not bool:
            raise TypeError("activation and restart flags must be explicit")


@dataclass(frozen=True, slots=True)
class Observation:
    """None while still running. Lost evidence is reported as Uncertain."""

    receipt: Receipt
    result: Terminal | Uncertain | None = None

    def __post_init__(self):
        if not isinstance(self.receipt, Receipt):
            raise TypeError("expected a receipt")
        if self.result is not None and not isinstance(self.result, (Terminal, Uncertain)):
            raise TypeError("invalid observation")


class CancelRequestResult(Enum):
    REQUESTED = "requested"
    REJECTED = "rejected"
    UNCERTAIN = "uncertain"
