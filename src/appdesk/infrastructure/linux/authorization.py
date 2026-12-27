"""In-process authorization fixture. No OS privileges, credentials or native binding."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from time import monotonic
from uuid import uuid4

from appdesk.application.ports.transactions import TransactionPort
from appdesk.domain.operations import (
    ApprovedPlan, Block, Effect, Intent, Observation, Plan, Receipt, Rejected, Terminal, Uncertain,
)
from appdesk.domain.protection import EffectEvidence, ScopeGuarantee, check_protection


@dataclass(frozen=True, slots=True)
class Peer:
    """Stand-in for authenticated transport identity, supplied by the service."""

    actor: str
    environment: str
    connection_id: str

    def __post_init__(self):
        if not all(isinstance(value, str) and value.strip()
                   for value in (self.actor, self.environment, self.connection_id)):
            raise ValueError("Incomplete peer identity")


class PolicyDecision(Enum):
    ALLOW = "allow"
    DENY = "deny"


@dataclass(frozen=True, slots=True)
class Resolution:
    """Provider facts obtained independently from the desktop's proposed plan."""

    plan: Plan
    scope: ScopeGuarantee
    evidence: Mapping[Effect, EffectEvidence]


class SimulatedAuthorizationService:
    """Service-side dependencies are fixed at composition, outside the caller API.

    The resolver looks up an operation ID in trusted fixture state. A real provider
    would also need an enforceable native guard through commit.
    """

    def __init__(self, writer: TransactionPort, *, binding: str,
                 peer: Callable[[], Peer], resolve: Callable[[str], Resolution | None],
                 policy: Callable[[Peer, Plan], PolicyDecision],
                 owns: Callable[[str], bool], clock: Callable[[], float] = monotonic):
        self.binding = binding
        self.session_id = uuid4().hex
        self._writer = writer
        self._peer = peer
        self._connected = peer()
        self._resolve = resolve
        self._policy = policy
        self._owns = owns
        self._clock = clock

    def plan(self, intent: Intent) -> Plan | Block:
        return self._writer.plan(intent)

    def observe(self, receipt: Receipt) -> Observation:
        return self._writer.observe(receipt)

    def _resolve_checked(self, approved: ApprovedPlan) -> Plan | None:
        op = approved.plan.intent.operation_id
        current = self._resolve(op)
        if not isinstance(current, Resolution):
            return None
        plan = current.plan
        if plan.optional_data or check_protection(plan, current.scope, current.evidence):
            return None
        peer = self._peer()
        if (not isinstance(peer, Peer) or peer != self._connected
                or peer.actor != plan.intent.actor or peer.environment != plan.intent.environment
                or self._owns(op) is not True
                or not approved.valid_for(plan, session_id=self.session_id, now=self._clock())):
            return None
        return plan

    def submit(self, approved: ApprovedPlan) -> Rejected | Receipt | Terminal | Uncertain:
        if type(approved) is not ApprovedPlan:
            return Rejected("Expected reviewed consent.")
        try:
            plan = self._resolve_checked(approved)
            if plan is None:
                return Rejected("Caller, protection or reviewed state could not be verified.")
            if self._policy(self._connected, plan) is not PolicyDecision.ALLOW:
                return Rejected("Service authorization denied.")
            # Authorization can wait. Reread all facts at the last safe abort point.
            if self._resolve_checked(approved) is None:
                return Rejected("Authorization context or effects changed. Review again.")
        except Exception:
            return Rejected("Service authorization unavailable.")

        # Exceptions from submission may represent lost replies. The coordinator
        # must reconcile them, never treat them as proven pre-effect denials.
        return self._writer.apply(approved)
