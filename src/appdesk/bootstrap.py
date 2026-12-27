"""Shared startup for the installed launcher and python -m appdesk."""

import argparse
from contextlib import closing, contextmanager
import os


@contextmanager
def change_session():
    """Create once per coordinator lifetime and share the gate across windows."""
    from .application.operations.reservations import ChangeGate
    from .infrastructure.linux.change_owner import change_owner

    with change_owner() as owns_session:
        yield ChangeGate(owns_session)


def recover_state(readers) -> bool:
    """Inspect existing state only. Missing state never triggers initialization."""
    import sqlite3
    from .application.operations.recovery import Recovery
    from .application.operations.reservations import ChangeGate
    from .application.ports.persistence import JournalConflict
    from .infrastructure.linux.change_owner import change_owner
    from .infrastructure.persistence.journal import SQLiteJournal
    from .infrastructure.persistence.sqlite import StateUnavailable, open_state, state_path

    if not state_path().is_file():
        return False
    with change_owner() as owns_session:
        if not owns_session():
            return False
        try:
            with closing(open_state()) as db:
                return Recovery(SQLiteJournal(db), ChangeGate(owns_session), readers).reconcile()
        except (StateUnavailable, JournalConflict, sqlite3.Error, ValueError, TypeError):
            return False


def load_activity():
    from .infrastructure.persistence.journal import read_activity
    from .infrastructure.persistence.sqlite import has_state_evidence, open_state

    if not has_state_evidence():
        return ()
    with closing(open_state(read_only=True)) as db:
        return read_activity(db)


def _service(partition, reader, probe, *, cache=True):
    from .application.capabilities import CapabilityRegistry
    from .application.inventory import InventoryService
    from .domain.capabilities import ReadOperation
    from .infrastructure.environment import probe_environment
    from .infrastructure.persistence.projections import InventoryCache

    registry = CapabilityRegistry()
    registry.register(ReadOperation.INVENTORY, partition, reader)
    return InventoryService(registry, partition, lambda generation: probe_environment(
        partition.environment, generation, {partition: probe}), cache=InventoryCache() if cache else None)


def build_inventory():
    from .domain.identity import Partition
    from .infrastructure.providers.debian.probe import probe_dpkg

    def reader():
        from .infrastructure.providers.debian.dpkg_inventory import DpkgReader

        return DpkgReader()

    return _service(Partition("host", "dpkg", "system", "system"), reader, probe_dpkg)


def _flatpak_roots(generation, token):
    from functools import partial
    from .infrastructure.environment import probe_environment
    from .infrastructure.providers.flatpak.inventory import FlatpakReader
    from .infrastructure.providers.flatpak.probe import probe_flatpak

    environment = probe_environment("host", generation, {}).environment
    probe = probe_flatpak(environment, token)
    services = tuple(_service(root.partition, partial(FlatpakReader, root, token), lambda: True)
                     for root in probe.roots)
    return services, probe.diagnostics


def _desktop_roots(generation, token):
    from functools import partial
    from .infrastructure.environment import probe_environment
    from .infrastructure.providers.debian.dpkg_inventory import DpkgReader
    from .infrastructure.providers.local.desktop_entries import DesktopReader, application_roots

    if probe_environment("host", generation, {}).environment != "host":
        return (), ("Desktop launchers are unavailable in confinement.",)
    seen = set()

    def owners(cancelled):
        return DpkgReader(timeout=2).desktop_owners(cancelled)

    reader = partial(DesktopReader, seen, owners)
    return tuple(_service(root, reader, lambda: True, cache=False) for root in application_roots()), ()


def build_sources():
    from .application.sources import InventorySource
    from .domain.identity import Partition
    from .infrastructure.providers.snap.inventory import SNAP_HOST, SnapReader

    # The bounded inventory request also tests connectivity. Avoid a second GET.
    snap = _service(SNAP_HOST, SnapReader, lambda: True)
    return (
        InventorySource.single("Debian", build_inventory()),
        InventorySource.single("Snap", snap),
        InventorySource("Flatpak", Partition("host", "flatpak", "roots", "system"), _flatpak_roots),
        InventorySource("Launchers", Partition("host", "desktop", "roots", "system"), _desktop_roots),
    )


def main() -> int:
    parser = argparse.ArgumentParser(prog="appdesk")
    parser.add_argument("--smoke-test", action="store_true", help="check startup and exit")
    args = parser.parse_args()
    if args.smoke_test:
        print("AppDesk startup OK")
        return 0

    if os.geteuid() == 0:
        parser.error("Run AppDesk as a regular user.")

    from .infrastructure.persistence.preferences import Preferences
    from .presentation.main_window import run
    from .application.details import DetailsService
    from .application.maintenance import MaintenanceService
    from .application.storage import StorageService
    from .infrastructure.linux.launcher import LinuxLauncher
    from .infrastructure.providers.debian.details import read_details
    from .infrastructure.providers.flatpak.permissions import read_permissions

    # The preview has no native transaction bindings. Unverifiable work stays paused.
    readers = {}
    recover_state(readers)
    storage = StorageService()
    details = DetailsService({"dpkg": read_details, "flatpak": read_permissions},
                             storage=storage)
    return run(Preferences(), inventory=build_sources(), details=details,
               maintenance=MaintenanceService(LinuxLauncher()), storage=storage,
               activity_read=load_activity, activity_retry=lambda: recover_state(readers))
