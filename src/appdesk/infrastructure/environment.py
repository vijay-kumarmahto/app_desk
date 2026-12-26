"""Probe only explicitly identified roots in the current execution environment."""

from collections.abc import Callable, Mapping
from datetime import datetime, timezone
import os
from pathlib import Path

from appdesk.domain.capabilities import EnvironmentSnapshot, RootAccess
from appdesk.domain.evidence import validate_generation
from appdesk.domain.identity import Partition


def probe_environment(environment: str, generation: int,
                      probes: Mapping[Partition, Callable[[], bool]]) -> EnvironmentSnapshot:
    """The build supplies its trusted environment ID. Unknown visibility fails closed.

    Each provider supplies a passive access check for its own native root.
    No host access is inferred from path names or installed executables.
    """
    validate_generation(generation)
    uid = os.geteuid()
    if environment == "host" and (
        any(os.environ.get(key) for key in ("FLATPAK_ID", "SNAP", "container"))
        or Path("/.flatpak-info").exists() or Path("/run/.containerenv").exists()
        or Path("/.dockerenv").exists()
    ):
        environment = "unknown"
    roots = []
    for partition, probe in probes.items():
        if not environment or environment == "unknown" or partition.environment != environment:
            continue
        if partition.root_id == "user" and partition.scope_owner != f"uid:{uid}":
            continue
        try:
            reason = None if probe() is True else "Root access not confirmed"
        except PermissionError:
            reason = "Permission denied"
        except (FileNotFoundError, ImportError):
            reason = "Root or probe dependency missing"
        except OSError as error:
            reason = f"Root probe failed: {error}"
        roots.append(RootAccess(partition, reason))
    return EnvironmentSnapshot(environment, uid, generation, datetime.now(timezone.utc), tuple(roots))
