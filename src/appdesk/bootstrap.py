"""Shared startup for the installed launcher and python -m appdesk."""

import argparse
import os


def build_inventory():
    from .application.capabilities import CapabilityRegistry
    from .application.inventory import InventoryService
    from .domain.capabilities import ReadOperation
    from .domain.identity import Partition
    from .infrastructure.environment import probe_environment
    from .infrastructure.persistence.projections import InventoryCache
    from .infrastructure.providers.debian.probe import probe_dpkg

    def reader():
        from .infrastructure.providers.debian.dpkg_inventory import DpkgReader

        return DpkgReader()

    partition = Partition("host", "dpkg", "system", "system")
    registry = CapabilityRegistry()
    registry.register(ReadOperation.INVENTORY, partition, reader)
    return InventoryService(registry, partition, lambda generation: probe_environment(
        partition.environment, generation, {partition: probe_dpkg}), cache=InventoryCache())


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

    return run(Preferences(), inventory=build_inventory())
