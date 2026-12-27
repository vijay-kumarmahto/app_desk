"""Pure checks for a single resolved package transaction."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from .identity import InstallKey
from .operations import Block, Effect, EffectKind, Enforcement, Plan
from .software import Metadata


class ScopeGuarantee(Enum):
    EXACT = "exact target and resolved dependencies"
    FULL_UPGRADE = "full upgrade only"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class EffectEvidence:
    """Provider assessment for one exact effect, including local ownership."""

    installation: InstallKey
    metadata: Metadata
    essential: bool | None
    exclusive_owner: bool | None = None


def check_protection(plan: Plan, scope: ScopeGuarantee,
                     evidence: Mapping[Effect, EffectEvidence]) -> Block | None:
    if scope is not ScopeGuarantee.EXACT:
        return Block("Provider cannot restrict changes to the selected target.")
    if plan.enforcement is not Enforcement.NATIVE_GUARD:
        return Block("Preview only. Provider cannot enforce the reviewed effects.")

    action = plan.intent.action
    if action not in ("install", "update", "uninstall"):
        return Block("Unsupported package action.")
    primary = EffectKind.REMOVAL if action == "uninstall" else EffectKind.PACKAGE
    key = plan.intent.target.key
    target = key.native_instance
    primary_count = 0
    for effect in plan.effects + plan.optional_data:
        facts = evidence.get(effect)
        if not isinstance(facts, EffectEvidence) or not isinstance(facts.metadata, Metadata):
            return Block(f"Missing protection evidence for {effect.resource}.")
        if facts.essential is True:
            return Block(f"Essential component: {effect.resource}.")
        if facts.essential is not False:
            return Block(f"Unknown essential status for {effect.resource}.")
        if facts.metadata.protection:
            return Block(f"Protected resource {effect.resource}: {facts.metadata.protection}")

        if effect.kind is EffectKind.REMOVAL:
            if action != "uninstall" or effect.resource != target:
                return Block(f"Unexpected removal of {effect.resource}.")
        if effect.kind is EffectKind.PACKAGE:
            if action == "uninstall" or effect.resource != target:
                return Block(f"Unexpected package change for {effect.resource}.")
        if effect.kind is EffectKind.DEPENDENCY:
            if (not isinstance(facts.installation, InstallKey)
                    or facts.installation.partition != key.partition
                    or facts.installation.native_instance != effect.resource):
                return Block(f"Unmatched dependency evidence for {effect.resource}.")
        elif facts.installation != key:
            return Block(f"Different installation for {effect.resource}.")
        if effect.kind is EffectKind.DATA and facts.exclusive_owner is not True:
            return Block(f"Exclusive ownership is unverified for {effect.resource}.")
        if effect.kind is primary:
            primary_count += 1

    if primary_count != 1:
        return Block("Expected exactly one change to the selected package.")
    return None
