"""Reconcile prior sessions from durable evidence without restoring consent."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from uuid import uuid4

from appdesk.application.ports.persistence import (
    Journal, JournalStep, Phase, Transition, Verification,
)
from appdesk.application.ports.transactions import Correlation, RecoveryReader
from appdesk.domain.operations import Observation, Outcome, Rejected, Terminal
from .reservations import ChangeGate


def verified_result(subject, result, verify: Callable) -> bool:
    """Both live and recovered work need a terminal report and a fresh reread."""
    if not isinstance(result, Terminal):
        return False
    try:
        return verify(subject, result) is True
    except Exception:
        return False


def _native_result(step: JournalStep, reader: RecoveryReader):
    if step.receipt is not None:
        observation = reader.observe(step.receipt)
        if isinstance(observation, Observation) and observation.receipt == step.receipt:
            return observation
        return None
    match = reader.correlate(step)
    if (isinstance(match, Correlation) and match.operation_id == step.operation_id
            and match.step_no == step.step_no and match.binding == step.binding
            and match.target == step.target):
        return match.result
    return None


class Recovery:
    """Run on the session owner's serialized worker before enabling changes."""

    def __init__(self, journal: Journal, gate: ChangeGate,
                 readers: Mapping[str, RecoveryReader]):
        self.journal = journal
        self.gate = gate
        self.readers = readers
        self._reservation = uuid4().hex

    def reconcile(self) -> bool:
        """False keeps changes paused. Retrying only repeats evidence checks."""
        if not self.gate.holds(self._reservation):
            if not self.gate.try_acquire(self._reservation):
                return False
        for step in self.journal.load_unfinished():
            if not self.gate.holds(self._reservation):
                return False
            self._recover(step)
        if self.journal.load_unfinished() or not self.gate.holds(self._reservation):
            return False
        self.gate.release(self._reservation)
        self._reservation = uuid4().hex
        return True

    def _advance(self, step: JournalStep, transition: Transition) -> JournalStep:
        if not self.gate.holds(self._reservation):
            raise RuntimeError("Session ownership lost during recovery")
        self.journal.advance(step, step.phase, transition)
        return replace(step, phase=transition.phase, generation=step.generation + 1)

    def _recover(self, step: JournalStep) -> None:
        if step.phase is Phase.REVIEWED:
            self._advance(step, Transition(
                Phase.CLOSED, result=Terminal(Outcome.SKIPPED),
                verification=Verification.NOT_STARTED))
            return

        reader = self.readers.get(step.binding)
        try:
            result = _native_result(step, reader) if reader is not None else None
        except Exception:
            # Unavailable service or lost reply cannot establish a terminal outcome.
            result = None

        if isinstance(result, Observation):
            if result.result is None and step.phase is Phase.ACCEPTED:
                # The exact job is still active. Keep its receipt for another poll.
                return
            result = result.result
        if (isinstance(result, Rejected) and step.receipt is None
                and step.phase in (Phase.DISPATCH_PENDING, Phase.UNRESOLVED)):
            self._advance(step, Transition(
                Phase.CLOSED, result=Terminal(Outcome.FAILED),
                verification=Verification.REJECTED))
            return
        if isinstance(result, Terminal):
            if step.phase is not Phase.RECONCILING:
                step = self._advance(step, Transition(Phase.RECONCILING))
            if verified_result(step, result, reader.verify):
                self._advance(step, Transition(
                    Phase.CLOSED, result=result, verification=Verification.VERIFIED))
                return
        if step.phase is not Phase.UNRESOLVED:
            self._advance(step, Transition(Phase.UNRESOLVED))
