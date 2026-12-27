"""Decode one dpkg-query record at a time without consulting APT."""

import os
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import subprocess
from time import monotonic
import re

from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation, InstallationState, optional_bytes
from .probe import DPKG_DATABASE, DPKG_QUERY


# Package is unqualified, unlike binary:Package. Architecture is part of the key.
QUERY_FORMAT = r"${Package}\t${Architecture}\t${Status}\t${Version}\t${Section}\t${Installed-Size}\n"


def parse_record(line: str, scope: InventoryScope) -> Installation | None:
    """Skip absent selections. Reject invalid output rather than report false absence."""
    if scope.partition.provider != "dpkg" or scope.partition.root_id != "system":
        raise ValueError("Expected a system dpkg partition")
    fields = line.removesuffix("\n").split("\t")
    size = fields.pop() if len(fields) == 6 else ""
    section = fields.pop().rsplit("/", 1)[-1] if len(fields) == 5 else ""
    name, architecture, status, version = fields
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

    software_type = {
        "libs": "Library", "libdevel": "Library", "devel": "Development tool",
    }.get(section, "System package")
    # Installed-Size is an estimate in KiB for the installed payload.
    installed_bytes = None
    if kind is InstallationState.INSTALLED and re.fullmatch(r"[0-9]{1,17}", size):
        installed_bytes = optional_bytes(int(size) * 1024)
    return Installation(
        installed_bytes=installed_bytes,
        key=InstallKey(scope.partition, name, architecture),
        name=name, version=version or None, revision=version or None, origin=None,
        input_format="deb", software_type=software_type, scope="system",
        state=kind, verified=True, generation=scope.generation,
    )


class DpkgReader:
    """One bounded native snapshot. No shell, inherited dpkg overrides or APT."""

    def __init__(self, database: Path = DPKG_DATABASE, *, timeout=8, max_bytes=16 * 1024 * 1024):
        self.database = database
        self.timeout = timeout
        self.max_bytes = max_bytes

    def _query(self, deadline, cancelled):
        return self.query(deadline, cancelled, QUERY_FORMAT)

    def query(self, deadline, cancelled, fmt, *targets):
        return self._run(deadline, cancelled, "-W", "-f=" + fmt, *targets)

    def desktop_owners(self, cancelled):
        return self.unique_owners(monotonic() + self.timeout, cancelled,
                                  "/usr/share/applications/*.desktop")

    def unique_owners(self, deadline, cancelled, *paths):
        """Retain architecture qualifiers and reject shared or diverted paths."""
        output = self._run(deadline, cancelled, "-S", "--", *paths)
        owners = {}
        for line in (output or "").splitlines():
            packages, sep, path = line.partition(": ")
            if sep:
                claims = owners.setdefault(path, set())
                claims.update(packages.split(", "))
        result = {}
        for path, claims in owners.items():
            if len(claims) == 1:
                name, _, arch = next(iter(claims)).partition(":")
                if re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", name):
                    result[path] = ("dpkg", name, arch or None)
        return result

    def _run(self, deadline, cancelled, *arguments):
        command = [DPKG_QUERY, f"--admindir={self.database}", *arguments]
        data = bytearray()
        with subprocess.Popen(command, env={"LC_ALL": "C"}, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                with DefaultSelector() as selector:
                    selector.register(proc.stdout, EVENT_READ)
                    while True:
                        remaining = deadline - monotonic()
                        if cancelled():
                            return None
                        if remaining <= 0:
                            raise TimeoutError
                        if not selector.select(min(remaining, 0.1)):
                            continue
                        chunk = os.read(proc.stdout.fileno(), 65536)
                        if not chunk:
                            break
                        if len(data) + len(chunk) > self.max_bytes:
                            raise OverflowError
                        data.extend(chunk)
                if proc.wait(timeout=max(0, deadline - monotonic())):
                    raise RuntimeError("dpkg-query failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
        return data.decode("utf-8")

    def inventory(self, scope: InventoryScope, cursor: str | None) -> ReadPage[Installation]:
        def failed(reason, coverage=Coverage.INCOMPLETE):
            return ReadPage(scope.partition, scope.generation, scope.predicate, coverage,
                            reason=reason)

        if cursor is not None or scope.predicate != "all":
            return failed("Only a full dpkg read is supported.")
        if scope.cancelled():
            return failed("The dpkg scan was cancelled.")
        deadline = monotonic() + self.timeout
        status = self.database / "status"
        try:
            before = status.stat()
            output = self._query(deadline, scope.cancelled)
            if output is None or scope.cancelled():
                return failed("The dpkg scan was cancelled.")
            after = status.stat()
            if (before.st_ino, before.st_mtime_ns) != (after.st_ino, after.st_mtime_ns):
                return failed("The dpkg database changed during the scan. Refresh to retry.")
            if output and not output.endswith("\n"):
                return failed("Truncated dpkg output.")
            records = []
            for line in output.splitlines():
                if scope.cancelled():
                    return failed("The dpkg scan was cancelled.")
                if monotonic() >= deadline:
                    raise TimeoutError
                item = parse_record(line, scope)
                if item is not None:
                    records.append(item)
        except (TimeoutError, subprocess.TimeoutExpired):
            return failed("The dpkg scan timed out.")
        except OverflowError:
            return failed("The dpkg scan exceeded its output limit.")
        except (PermissionError, FileNotFoundError):
            return failed("The dpkg database or reader is inaccessible.", Coverage.INACCESSIBLE)
        except (OSError, RuntimeError, ValueError):
            return failed("Could not read a complete dpkg inventory.")
        if scope.cancelled():
            return failed("The dpkg scan was cancelled.")
        return ReadPage(scope.partition, scope.generation, scope.predicate, Coverage.COMPLETE,
                        records=tuple(records))
