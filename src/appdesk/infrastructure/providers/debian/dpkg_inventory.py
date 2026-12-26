"""Decode one dpkg-query record at a time without consulting APT."""

import re

from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation, InstallationState


# Package is unqualified, unlike binary:Package. Architecture is part of the key.
QUERY_FORMAT = r"${Package}\t${Architecture}\t${Status}\t${Version}\n"


def parse_record(line: str, scope: InventoryScope) -> Installation | None:
    """Skip absent selections. Reject invalid output rather than report false absence."""
    if scope.partition.provider != "dpkg" or scope.partition.root_id != "system":
        raise ValueError("Expected a system dpkg partition")
    name, architecture, status, version = line.removesuffix("\n").split("\t")
    selection, error, state = status.split()
    if selection not in {"unknown", "install", "hold", "deinstall", "purge"}:
        raise ValueError("Unknown dpkg selection")
    if error not in {"ok", "reinstreq"}:
        raise ValueError("Unknown dpkg error flag")
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", name):
        raise ValueError("Invalid dpkg package name")
    if state == "not-installed":
        return None
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", architecture):
        raise ValueError("Invalid dpkg architecture")

    if state == "config-files":
        kind = InstallationState.RESIDUAL
    elif state in {"half-installed", "unpacked", "half-configured"}:
        kind = InstallationState.BROKEN
    elif state in {"installed", "triggers-awaited", "triggers-pending"}:
        kind = InstallationState.BROKEN if error == "reinstreq" else InstallationState.INSTALLED
    else:
        raise ValueError("Unknown dpkg package state")
    if not version and kind is not InstallationState.RESIDUAL:
        raise ValueError("Missing package version")

    return Installation(
        key=InstallKey(scope.partition, name, architecture),
        name=name, version=version or None, revision=version or None, origin=None,
        input_format="deb", software_type="System package", scope="system",
        state=kind, verified=True, generation=scope.generation,
    )
