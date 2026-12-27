"""Resolve the one supported Open target and recheck it on dispatch."""

from appdesk.domain.software import InstallationState
from .ports.desktop import Launcher, LaunchResult, LaunchRoute, LaunchStatus


class MaintenanceService:
    def __init__(self, launcher: Launcher):
        self.launcher = launcher

    def candidate(self, items, stale):
        matches = [item for item in items
                   if item.verified_aliases and item.verified and item.key not in stale
                   and item.state is InstallationState.INSTALLED and not item.metadata.protection
                   and self.launcher.supports(item)]
        return matches[0] if len(matches) == 1 else None

    def resolve(self, item, cancelled):
        result = self.launcher.resolve(item, stale=False, cancelled=cancelled)
        if isinstance(result, LaunchRoute) and (result.key, result.generation) == (item.key, item.generation):
            return result
        return None

    def open(self, item, route, cancelled):
        if (not isinstance(route, LaunchRoute) or route.key != item.key
                or route.generation != item.generation or not self.candidate([item], set())):
            return LaunchResult(item.key, LaunchStatus.BLOCKED, "Installation changed. Refresh to check again.")
        return self.launcher.launch(item, route, stale=False, cancelled=cancelled)
