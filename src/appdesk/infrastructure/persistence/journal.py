"""Atomic review manifests and conditional transitions on a dedicated state connection."""

from contextlib import contextmanager
from datetime import UTC, datetime
import json
import re
import sqlite3

from appdesk.application.ports.persistence import (
    ActivityEntry, JournalConflict, JournalStep, Phase, ReviewStep, Transition, Verification,
)
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import ApprovedPlan, Effect, EffectKind, Outcome, Receipt, Terminal


_ALLOWED = {
    Phase.REVIEWED: {Phase.DISPATCH_PENDING, Phase.CLOSED},
    Phase.DISPATCH_PENDING: {Phase.ACCEPTED, Phase.RECONCILING, Phase.UNRESOLVED, Phase.CLOSED},
    Phase.ACCEPTED: {Phase.RECONCILING, Phase.UNRESOLVED},
    Phase.RECONCILING: {Phase.CLOSED, Phase.UNRESOLVED},
    Phase.UNRESOLVED: {Phase.RECONCILING, Phase.CLOSED},
    Phase.CLOSED: set(),
}


def _identifier(value: str) -> str:
    # Only provider identifiers, never URLs, commands, credentials or diagnostic text.
    if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_./:+~-]{1,512}", value)
            or "://" in value):
        raise ValueError("Journal requires a bounded provider identifier")
    return value


def _effects(items):
    return [(item.kind.value, _identifier(item.resource), _identifier(item.change))
            for item in items]


def _decode_effects(items):
    return tuple(Effect(EffectKind(kind), resource, change) for kind, resource, change in items)


def _validate(step: JournalStep, expected: Phase, change: Transition):
    if (not isinstance(expected, Phase) or step.phase is not expected
            or not isinstance(change.phase, Phase) or change.phase not in _ALLOWED[expected]):
        raise JournalConflict("Illegal phase transition")
    if change.phase is Phase.ACCEPTED:
        receipt = change.receipt
        if (not isinstance(receipt, Receipt) or receipt.operation_id != step.operation_id
                or receipt.binding != step.binding):
            raise JournalConflict("Receipt does not match this step")
        _identifier(receipt.handle)
    elif change.receipt is not None:
        raise JournalConflict("Receipt only valid at acceptance")
    if change.phase is not Phase.CLOSED:
        if change.result is not None or change.verification is not None:
            raise JournalConflict("Only a closed step has a final result")
        return
    if not isinstance(change.result, Terminal):
        raise JournalConflict("Missing terminal result")
    outcome = change.result.outcome
    if expected is Phase.REVIEWED:
        valid = (change.verification is Verification.NOT_STARTED
                 and outcome in (Outcome.SKIPPED, Outcome.CANCELLED))
    elif expected in (Phase.DISPATCH_PENDING, Phase.UNRESOLVED):
        valid = (step.receipt is None and change.verification is Verification.REJECTED
                 and outcome is Outcome.FAILED)
    else:
        valid = change.verification is Verification.VERIFIED
    if not valid:
        raise JournalConflict("Outcome lacks matching verification")


class SQLiteJournal:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    @contextmanager
    def _write(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            # SQLITE_FULL can already have rolled back the transaction.
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def save_review(self, steps: tuple[ReviewStep, ...], *, approved_utc: datetime) -> None:
        if not isinstance(steps, tuple) or not steps or approved_utc.utcoffset() is None:
            raise ValueError("Ordered steps and an aware approval time are required")
        approved = approved_utc.astimezone(UTC).isoformat()
        with self._write():
            for number, step in enumerate(steps, 1):
                if not isinstance(step.approved, ApprovedPlan):
                    raise TypeError("Expected live approval")
                plan = step.approved.plan
                intent = plan.intent
                stamp = intent.target
                key = stamp.key
                root = key.partition
                identity = (intent.operation_id, intent.actor, root.environment,
                            step.approved.session_id)
                if number == 1:
                    owner = identity
                elif owner != identity:
                    raise ValueError("Steps must share operation, actor, environment and session")
                for value in (intent.operation_id, intent.actor, intent.action, root.environment,
                              root.provider, root.root_id, root.scope_owner, key.native_instance,
                              key.architecture, stamp.revision, plan.content_id, step.binding,
                              plan.revision):
                    _identifier(value)
                if key.parallel_slot:
                    _identifier(key.parallel_slot)
                if stamp.origin is not None:
                    _identifier(stamp.origin)
                if stamp.lifecycle_token is not None:
                    _identifier(stamp.lifecycle_token)
                target_id = json.dumps([1, root.environment, root.provider, root.root_id,
                                        root.scope_owner, key.native_instance, key.architecture,
                                        key.parallel_slot])
                observed = json.dumps([stamp.revision, stamp.incarnation, stamp.lifecycle_token])
                effects = json.dumps([_effects(plan.effects), _effects(plan.optional_data)])
                self.db.execute("""
                    INSERT INTO step(operation_id, step_no, actor, environment, action, binding,
                                     revision, approved_utc, expected_effects, phase, updated_utc)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'reviewed', ?)
                """, (intent.operation_id, number, intent.actor, root.environment, intent.action,
                      step.binding, plan.revision, approved, effects, datetime.now(UTC).isoformat()))
                self.db.execute("""
                    INSERT INTO target(operation_id, step_no, target_id, role, observed_stamp,
                                       desired_content, scope, origin)
                    VALUES (?, ?, ?, 'primary', ?, ?, ?, ?)
                """, (intent.operation_id, number, target_id, observed, plan.content_id,
                      root.scope_owner, stamp.origin))

    def advance(self, step: JournalStep, expected_phase: Phase, result: Transition) -> None:
        _validate(step, expected_phase, result)
        key = (step.operation_id, step.step_no)
        terminal = result.result
        with self._write():
            if result.phase is Phase.DISPATCH_PENDING and self.db.execute("""
                SELECT 1 FROM step WHERE operation_id=? AND step_no<?
                AND (phase <> 'closed' OR outcome IS NOT 'success')
            """, key).fetchone():
                raise JournalConflict("Earlier steps have not succeeded")
            changed = self.db.execute("""
                UPDATE step SET phase=?, generation=generation+1, updated_utc=?,
                    native_reference=coalesce(?, native_reference), outcome=?, reason=?
                WHERE operation_id=? AND step_no=? AND phase=? AND generation=? AND binding=?
            """, (result.phase, datetime.now(UTC).isoformat(),
                  result.receipt.handle if result.receipt else None,
                  terminal.outcome.value if terminal else None,
                  "needs_verification" if result.phase is Phase.UNRESOLVED else None,
                  *key, expected_phase, step.generation, step.binding))
            if changed.rowcount != 1:
                raise JournalConflict("Missing or stale journal step")
            if terminal:
                updated = self.db.execute("""
                    UPDATE target SET result=?, verification=?, activation_pending=?,
                        restart_required=? WHERE operation_id=? AND step_no=?
                """, (terminal.outcome.value, result.verification, terminal.activation_pending,
                      terminal.restart_required, *key))
                if updated.rowcount != 1:
                    raise JournalConflict("Incomplete target manifest")

    def load_unfinished(self) -> tuple[JournalStep, ...]:
        rows = self.db.execute("""
            SELECT operation_id, step_no, phase, generation, actor, action, binding, revision,
                   target_id, observed_stamp, origin, desired_content, expected_effects,
                   native_reference
            FROM step LEFT JOIN target USING (operation_id, step_no)
            WHERE phase <> 'closed' ORDER BY operation_id, step_no
        """)
        steps = []
        for (op, number, phase, generation, actor, action, binding, revision, target_id,
             observed, origin, content, effects, handle) in rows:
            if target_id is None:
                raise JournalConflict("Missing target")
            version, env, provider, root, owner, native, arch, slot = json.loads(target_id)
            if version != 1:
                raise JournalConflict("Unknown target encoding")
            key = InstallKey(Partition(env, provider, root, owner), native, arch, slot)
            current, incarnation, lifecycle = json.loads(observed)
            stamp = TargetStamp(key, current, origin, incarnation, lifecycle)
            required, optional = json.loads(effects)
            steps.append(JournalStep(
                op, number, Phase(phase), generation, actor, action, binding, revision,
                stamp, content, _decode_effects(required), _decode_effects(optional),
                Receipt(op, binding, handle) if handle is not None else None))
        return tuple(steps)


def read_activity(db: sqlite3.Connection) -> tuple[ActivityEntry, ...]:
    """Keep every unfinished operation and the latest 50 completed operations."""
    rows = db.execute("""
        WITH operations AS (
            SELECT operation_id, max(updated_utc) AS latest,
                   max(phase <> 'closed') AS pending FROM step GROUP BY operation_id
        ), recent AS (
            SELECT operation_id FROM operations WHERE NOT pending
            ORDER BY latest DESC, operation_id LIMIT 50
        )
        SELECT operation_id, step_no, action, target_id, updated_utc, phase, outcome,
               verification, activation_pending, restart_required, native_reference IS NOT NULL
        FROM operations JOIN step USING(operation_id) JOIN target USING(operation_id, step_no)
        WHERE pending OR operation_id IN recent
        ORDER BY pending DESC, latest DESC, operation_id, step_no
    """)
    entries = []
    for (op, number, action, target, updated, phase, outcome, verification,
         activation, restart, receipt) in rows:
        version, _, provider, _, _, native, arch, slot = json.loads(target)
        if version != 1:
            raise JournalConflict("Unknown activity target encoding")
        entries.append(ActivityEntry(
            op, number, action, f"{native} ({slot})" if slot else native, provider, arch,
            datetime.fromisoformat(updated), Phase(phase), Outcome(outcome) if outcome else None,
            Verification(verification) if verification else None, bool(activation), bool(restart),
            bool(receipt)))
    return tuple(entries)
