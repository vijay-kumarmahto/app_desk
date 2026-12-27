"""Single-step change sequencing. Only the pending-to-submit path calls submit."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from time import monotonic

from appdesk.application.ports.persistence import (
    Journal, JournalStep, Phase, ReviewStep, Transition, Verification,
)
from appdesk.application.ports.transactions import AuthorizedTransactions
from appdesk.domain.operations import (
    ApprovedPlan, Block, Effect, Intent, Observation, Outcome, Plan, Receipt,
    Rejected, Terminal, Uncertain,
)
from appdesk.domain.protection import EffectEvidence, ScopeGuarantee
from .planning import prepare_review
from .recovery import verified_result
from .reservations import ChangeGate, Reservation


class Coordinator:
    """One binding and one target. Run on the owner's serialized worker."""

    def __init__(self, service: AuthorizedTransactions, journal: Journal, gate: ChangeGate, *,
                 assess: Callable[[Plan], tuple[ScopeGuarantee, Mapping[Effect, EffectEvidence]]],
                 preflight: Callable[[ApprovedPlan], bool],
                 verify: Callable[[Plan, Terminal], bool],
                 invalidate: Callable[[Intent], None],
                 clock: Callable[[], float] = monotonic):
        self.service = service
        self.journal = journal
        self.gate = gate
        self.binding = service.binding
        self.assess = assess
        self.preflight = preflight
        self.verify = verify
        self.invalidate = invalidate
        self.clock = clock
        self.session_id = service.session_id
        self.pending_receipt: Receipt | None = None
        self._observing: tuple[JournalStep, Plan] | None = None

    def review(self, intent: Intent) -> Plan | Block:
        plan = self.service.plan(intent)
        if isinstance(plan, Block):
            return plan
        if plan.optional_data:
            return Block("Optional cleanup requires a separate step.")
        scope, evidence = self.assess(plan)
        return prepare_review(intent, plan, scope=scope, evidence=evidence)

    def run_reviewed(self, reviewed: Plan):
        """Worker entry after asynchronous confirmation. Never substitute a new plan."""
        if reviewed.optional_data:
            return Block("Optional cleanup requires a separate step.")
        return self.run(reviewed.intent, lambda current: current == reviewed)

    def run(self, intent: Intent, confirm: Callable[[Plan], bool]
            ) -> Block | Reservation | Rejected | Terminal | Uncertain | Receipt:
        plan = self.review(intent)
        if isinstance(plan, Block):
            return plan
        if confirm(plan) is not True:
            return Rejected("Review declined.")
        now = self.clock()
        if now >= plan.expires_at:
            return Block("Review expired.")
        approved = ApprovedPlan(plan, self.session_id, now)
        approved_utc = datetime.now(UTC)
        op = intent.operation_id
        reservation = self.gate.try_acquire(op)
        if not reservation:
            return reservation

        # Storage errors propagate with the gate held. Never infer that a failed
        # commit means it is safe to submit or repeat a native request.
        if self.journal.load_unfinished():
            self.gate.release(op)
            return Block("Earlier work needs reconciliation.")
        self.journal.save_review((ReviewStep(approved, self.binding),), approved_utc=approved_utc)
        step, = self.journal.load_unfinished()
        if (step.operation_id != op or step.phase is not Phase.REVIEWED
                or step.binding != self.binding or step.target != intent.target):
            raise RuntimeError("Unexpected durable review")

        # Preflight can veto a request but cannot authorize a submission.
        permitted = False
        try:
            if (self.gate.holds(op)
                    and approved.valid_for(plan, session_id=self.session_id, now=self.clock())
                    and self.preflight(approved) is True):
                current = self.review(intent)
                permitted = (isinstance(current, Plan) and self.gate.holds(op)
                             and approved.valid_for(current, session_id=self.session_id,
                                                    now=self.clock()))
        except Exception:
            # A failed authorization or resolution cannot imply permission.
            permitted = False
        if not permitted:
            self._close(step, Terminal(Outcome.SKIPPED), Verification.NOT_STARTED)
            return Rejected("Authorization, ownership or review is no longer valid.")

        step = self._advance(step, Phase.DISPATCH_PENDING)
        if not self.gate.holds(op) or not approved.valid_for(
                plan, session_id=self.session_id, now=self.clock()):
            self._close(step, Terminal(Outcome.FAILED), Verification.REJECTED)
            return Rejected("Approval expired or ownership lost before submission.")
        try:
            reply = self.service.submit(approved)
        except Exception:
            return self._uncertain(step, intent)
        if isinstance(reply, Rejected):
            self._close(step, Terminal(Outcome.FAILED), Verification.REJECTED)
            return reply
        if isinstance(reply, Receipt):
            if reply.operation_id != op or reply.binding != self.binding:
                return self._uncertain(step, intent)
            self.pending_receipt = reply
            step = self._advance(step, Phase.ACCEPTED, receipt=reply)
            return self._observe(step, plan)
        return self._verify(step, plan, reply)

    def _advance(self, step: JournalStep, phase: Phase, *, receipt=None) -> JournalStep:
        self.journal.advance(step, step.phase, Transition(phase, receipt=receipt))
        return replace(step, phase=phase, generation=step.generation + 1,
                       receipt=receipt or step.receipt)

    def poll(self) -> Receipt | Terminal | Uncertain:
        """Observe a running request again without re-entering submission."""
        if self._observing is None:
            raise ValueError("No running request to observe")
        step, plan = self._observing
        if not self.gate.holds(step.operation_id):
            raise RuntimeError("Change ownership lost")
        self._observing = None
        return self._observe(step, plan)

    def _observe(self, step: JournalStep, plan: Plan):
        try:
            observation = self.service.observe(step.receipt)
        except Exception:
            return self._uncertain(step, plan.intent)
        if not isinstance(observation, Observation) or observation.receipt != step.receipt:
            return self._uncertain(step, plan.intent)
        if observation.result is None:
            self._observing = (step, plan)
            return step.receipt
        return self._verify(step, plan, observation.result)

    def _verify(self, step: JournalStep, plan: Plan, result):
        if not isinstance(result, Terminal):
            return self._uncertain(step, plan.intent)
        step = self._advance(step, Phase.RECONCILING)
        if not verified_result(plan, result, self.verify):
            return self._uncertain(step, plan.intent)
        self._close(step, result, Verification.VERIFIED, invalidate=plan.intent)
        return result

    def _uncertain(self, step: JournalStep, intent: Intent) -> Uncertain:
        self._advance(step, Phase.UNRESOLVED)
        self.invalidate(intent)
        return Uncertain("Needs verification. Changes remain paused.")

    def _close(self, step, result, verification, *, invalidate=None):
        self.journal.advance(step, step.phase, Transition(
            Phase.CLOSED, result=result, verification=verification))
        self.pending_receipt = None
        if invalidate is not None:
            self.invalidate(invalidate)
        if self.gate.holds(step.operation_id):
            self.gate.release(step.operation_id)
