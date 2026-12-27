"""Publish complete inventory partitions without holding locks during discovery."""

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
import json
import sqlite3
from threading import Lock

from appdesk.domain.evidence import ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState
from .sqlite import open_cache


_publication_lock = Lock()


def _partition_id(partition: Partition) -> str:
    return json.dumps([1, partition.environment, partition.provider, partition.root_id,
                       partition.scope_owner], separators=(",", ":"))


def start_scan(db: sqlite3.Connection, partition: Partition, *, cancelled=lambda: False) -> int | None:
    """Reserve a generation before reading. A newer reservation supersedes this one."""
    key = _partition_id(partition)
    if db.in_transaction:
        raise RuntimeError("Inventory publication requires an idle connection")
    with _publication_lock, db:
        db.execute("BEGIN IMMEDIATE")
        if cancelled():
            return None
        return db.execute("""
            INSERT INTO inventory_scan (partition, generation, pending) VALUES (?, 1, 1)
            ON CONFLICT(partition) DO UPDATE SET generation = generation + 1, pending = 1
            RETURNING generation
        """, (key,)).fetchone()[0]


def _rows(page: ReadPage[Installation], partition: str):
    observed = datetime.now(timezone.utc).isoformat()
    partition_fields = json.loads(partition)
    rows = {}
    for item in page.records:
        if item.key.partition != page.partition or item.generation != page.generation:
            raise ValueError("Installation outside the scanned partition or generation")
        key = item.key
        encoded = json.dumps([1, partition_fields, key.native_instance, key.architecture,
                              key.parallel_slot], separators=(",", ":"))
        if encoded in rows:
            raise ValueError("Duplicate installation key")
        rows[encoded] = (encoded, partition, item.app_key, item.name, item.name.casefold(),
                         key.native_instance.casefold(), item.software_type, item.scope,
                         item.input_format, item.origin, item.version, item.revision,
                         item.state.value, item.verified, item.generation, observed)
    return rows.values()


def publish_inventory(db: sqlite3.Connection, page: ReadPage[Installation], *,
                      cancelled=lambda: False) -> bool:
    """Consume one full-scan result. Return False if no new baseline was published."""
    partition = _partition_id(page.partition)
    complete = page.complete and page.predicate == "all"
    rows = _rows(page, partition) if complete else ()
    if db.in_transaction:
        raise RuntimeError("Inventory publication requires an idle connection")
    with _publication_lock, db:
        db.execute("BEGIN IMMEDIATE")
        if cancelled():
            return False
        claimed = db.execute("""
            UPDATE inventory_scan SET pending = 0
            WHERE partition = ? AND generation = ? AND pending = 1
        """, (partition, page.generation))
        if not claimed.rowcount or not complete:
            return False

        # Preserve incarnation on upgrades. Residual configuration ends active occupancy.
        db.executemany("""
            INSERT OR REPLACE INTO installation (
                install_key, partition, app_key, name, normalized_name, normalized_native_id,
                software_type, scope, input_format, origin, version, revision, state, verified,
                generation, observed_at_utc, stale, incarnation
            ) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15, ?16,
                      0, coalesce(
                          (SELECT incarnation + (state = 'residual' AND ?13 != 'residual')
                           FROM installation WHERE install_key = ?1),
                          (SELECT incarnation + 1 FROM retired_installation WHERE install_key = ?1),
                          1))
        """, rows)
        if cancelled():
            db.rollback()
            return False
        args = (partition, page.generation)
        db.execute("""
            INSERT OR REPLACE INTO retired_installation (install_key, incarnation)
            SELECT install_key, incarnation FROM installation
            WHERE partition = ? AND generation < ?
        """, args)
        db.execute("DELETE FROM installation WHERE partition = ? AND generation < ?", args)
        db.execute("UPDATE inventory_scan SET published = generation WHERE partition = ?",
                   (partition,))
        # Last cooperative cancellation point before the transaction commits.
        if cancelled():
            db.rollback()
            return False
        return True


def load_inventory(db, partition):
    """Read only the requested partition. Callers must display these facts as stale."""
    encoded = _partition_id(partition)
    fields = json.loads(encoded)
    rows = db.execute("""
        SELECT install_key, app_key, name, software_type, scope, input_format, origin,
               version, revision, state, verified, generation
        FROM installation WHERE partition = ?
    """, (encoded,))
    items = []
    for key, app, name, kind, scope, fmt, origin, version, rev, state, verified, gen in rows:
        schema, root, native, arch, slot = json.loads(key)
        if schema != 1 or root != fields:
            raise ValueError("Unexpected cached identity")
        items.append(Installation(
            key=InstallKey(partition, native, arch, slot), app_key=app, name=name,
            software_type=kind, scope=scope, input_format=fmt, origin=origin,
            version=version, revision=rev, state=InstallationState(state),
            verified=bool(verified), generation=gen,
        ))
    return tuple(items)


class InventoryCache:
    """Keep durable scan generations separate from per-window request numbers."""

    def begin(self, partition, cancelled, preview):
        try:
            with closing(open_cache()) as db:
                generation = start_scan(db, partition, cancelled=cancelled)
                if generation is not None and preview is not None:
                    preview(load_inventory(db, partition))
                return generation
        except (sqlite3.Error, ValueError, TypeError) as exc:
            raise OSError("Inventory cache unavailable") from exc

    def publish(self, page, generation, cancelled):
        durable = replace(page, generation=generation, records=tuple(
            replace(item, generation=generation) for item in page.records
        ))
        try:
            with closing(open_cache()) as db:
                return publish_inventory(db, durable, cancelled=cancelled)
        except (sqlite3.Error, ValueError) as exc:
            raise OSError("Inventory cache update failed") from exc
