"""Native transaction boundaries. Read-only providers need none of these ports."""

from typing import Protocol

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
