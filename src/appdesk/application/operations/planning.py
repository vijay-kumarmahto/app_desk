"""Gate resolved fixture plans before presenting them for consent."""

from collections.abc import Mapping

from appdesk.domain.operations import Block, Effect, Intent, Plan
from appdesk.domain.protection import EffectEvidence, ScopeGuarantee, check_protection


def prepare_review(intent: Intent, resolved: Plan | Block, *,
                   scope: ScopeGuarantee,
                   evidence: Mapping[Effect, EffectEvidence]) -> Plan | Block:
    """Require the original request and fresh assessments of all resolved effects."""
    if isinstance(resolved, Block):
        return resolved
    if resolved.intent != intent:
        return Block("Resolved transaction differs from the requested intent.")
    return check_protection(resolved, scope, evidence) or resolved
