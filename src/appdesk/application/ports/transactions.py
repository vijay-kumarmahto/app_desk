"""Native transaction boundaries. Read-only providers need none of these ports."""

from dataclasses import dataclass
from typing import Protocol

from appdesk.application.ports.persistence import JournalStep
from appdesk.domain.identity import TargetStamp
from appdesk.domain.operations import (
    ApprovedPlan, Block, CancelRequestResult, Intent, Observation, Plan,
    Receipt, Rejected, Terminal, Uncertain,
)


class TransactionPort(Protocol):
    def plan(self, intent: Intent) -> Plan | Block: ...

    def apply(self, approved: ApprovedPlan) -> Rejected | Receipt | Terminal | Uncertain:
        """Recheck consent and resolved effects while safe abort remains possible."""
        ...

    def observe(self, receipt: Receipt) -> Observation: ...


class CancellationPort(Protocol):
    def cancel(self, receipt: Receipt) -> CancelRequestResult:
        """Request cancellation. Only later observation can establish its outcome."""
        ...


@dataclass(frozen=True, slots=True)
class Correlation:
    """Native evidence for a request whose receipt was never recorded."""

    operation_id: str
    step_no: int
    binding: str
    target: TargetStamp
    result: Terminal | Rejected


class RecoveryReader(Protocol):
    """Read-only provider surface. No planning, authorization or dispatch."""

    def correlate(self, step: JournalStep) -> Correlation | None:
        """Find authoritative native completion or pre-effect rejection for this request."""
        ...

    def observe(self, receipt: Receipt) -> Observation: ...

    def verify(self, step: JournalStep, result: Terminal) -> bool:
        """Independently check the reviewed postconditions against current state."""
        ...


class AuthorizedTransactions(Protocol):
    """One service connection. Submission accepts consent, never a client verdict."""

    binding: str
    session_id: str

    def plan(self, intent: Intent) -> Plan | Block: ...

    def submit(self, approved: ApprovedPlan) -> Rejected | Receipt | Terminal | Uncertain: ...

    def observe(self, receipt: Receipt) -> Observation: ...
