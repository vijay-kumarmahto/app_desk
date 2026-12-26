from dataclasses import replace
import os
import unittest
from unittest.mock import Mock, patch

from appdesk.application.capabilities import Binding, CapabilityRegistry
from appdesk.domain.capabilities import ReadOperation, Unavailable
from appdesk.domain.identity import Partition
from appdesk.infrastructure.environment import probe_environment


class CapabilityTest(unittest.TestCase):
    def setUp(self):
        self.registry = CapabilityRegistry()
        self.system = Partition("test-host", "flatpak", "system", "system")
        self.user = replace(self.system, root_id="user", scope_owner=f"uid:{os.geteuid()}")
        self.inventory = ReadOperation.INVENTORY

    def test_missing_dependency_is_local_and_retryable(self):
        snapshot = probe_environment("test-host", 7, {self.system: lambda: True, self.user: lambda: True})
        reader = Mock(spec=["inventory"])
        system = Mock(side_effect=[ModuleNotFoundError("missing binding"), reader])
        user = Mock(return_value=reader)
        self.registry.register(self.inventory, self.system, system)
        self.registry.register(self.inventory, self.user, user)
        system.assert_not_called()
        failed = self.registry.resolve(snapshot, self.inventory, self.system)
        self.assertIsInstance(failed, Unavailable)
        self.assertIn("missing binding", failed.reason)
        user.assert_not_called()
        bound = self.registry.resolve(snapshot, self.inventory, self.user)
        self.assertIs(bound.reader, reader)
        self.assertEqual(bound.generation, 7)
        self.assertEqual(bound.partition, self.user)
        self.assertIsInstance(self.registry.resolve(snapshot, self.inventory, self.system), Binding)

    def test_same_root_operations_are_independent(self):
        snapshot = probe_environment("test-host", 1, {self.system: lambda: True})
        factory = Mock(return_value=Mock(spec=["inventory"]))
        self.registry.register(self.inventory, self.system, factory)
        self.registry.register(ReadOperation.CATALOG, self.system, lambda: Mock(spec=["inventory"]))
        for operation in (ReadOperation.CATALOG, ReadOperation.UPDATES):
            self.assertIsInstance(self.registry.resolve(snapshot, operation, self.system), Unavailable)
        factory.assert_not_called()
        self.assertIsInstance(self.registry.resolve(snapshot, self.inventory, self.system), Binding)
        with self.assertRaises(ValueError):
            self.registry.register("remove", self.system, factory)

    def test_sandbox_does_not_probe_or_bind_host(self):
        local = replace(self.system, environment="sandbox")
        host_probe = Mock(return_value=True)
        factory = Mock()
        self.registry.register(self.inventory, self.system, factory)
        self.registry.register(self.inventory, local, lambda: Mock(spec=["inventory"]))
        snapshot = probe_environment("sandbox", 2, {self.system: host_probe, local: lambda: True})
        host_probe.assert_not_called()
        self.assertIsInstance(self.registry.resolve(snapshot, self.inventory, local), Binding)
        self.assertIsInstance(self.registry.resolve(snapshot, self.inventory, self.system), Unavailable)
        factory.assert_not_called()

    def test_denied_and_other_user_roots_are_isolated(self):
        other = replace(self.user, scope_owner=f"uid:{os.geteuid() + 1}")
        forbidden = Mock()
        snapshot = probe_environment("test-host", 3, {
            other: forbidden, self.system: Mock(side_effect=PermissionError), self.user: lambda: True,
        })
        for root in (self.system, other):
            self.registry.register(self.inventory, root, forbidden)
            self.assertIsInstance(self.registry.resolve(snapshot, self.inventory, root), Unavailable)
        forbidden.assert_not_called()
        self.registry.register(self.inventory, self.user, lambda: Mock(spec=["inventory"]))
        self.assertIsInstance(self.registry.resolve(snapshot, self.inventory, self.user), Binding)

    def test_confinement_overrides_host_hint(self):
        host = replace(self.system, environment="host")
        probe = Mock(return_value=True)
        with patch.dict(os.environ, FLATPAK_ID="test.appdesk"):
            snapshot = probe_environment("host", 4, {host: probe})
        self.assertEqual(snapshot.roots, ())
        probe.assert_not_called()
