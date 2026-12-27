from dataclasses import replace
import unittest

from appdesk.application.inventory import InventoryCriteria, filter_inventory
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState


def item(name, provider="dpkg", scope="system", kind="Library", fmt="deb"):
    root = Partition("host", provider, scope, "system" if scope == "system" else "uid:1000")
    return Installation(key=InstallKey(root, name, "amd64"), name=name, version="1",
                        revision="1", origin=None, input_format=fmt, software_type=kind,
                        scope=scope, state=InstallationState.INSTALLED, verified=True, generation=1)


class InventoryFiltersTest(unittest.TestCase):
    def setUp(self):
        self.apt = item("apt", kind="System package")
        self.java = item("libjava")
        self.app = item("Java IDE", "flatpak", "user", "Application", "flatpak")
        self.rows = [self.apt, self.java, self.app, item("other"), item("java-tool", kind="System package")]

    def test_intersection_and_multiple_choices(self):
        criteria = InventoryCriteria("  JaVa ", sources={"apt"}, scopes={"system"}, types={"library"})
        self.assertEqual(filter_inventory(self.rows, criteria), [self.java])
        both = replace(criteria, sources={"apt", "flatpak"}, types={"application", "library"})
        self.assertEqual(filter_inventory(self.rows, both), [self.java])
        self.assertEqual(filter_inventory(self.rows, replace(both, scopes=set())), [self.java, self.app])

    def test_format_and_manager_are_independent(self):
        other = item("other", "local")
        apt_only = item("via-apt", "apt", fmt=None)
        rows = [self.apt, self.java, apt_only, other]
        self.assertEqual(filter_inventory(rows, InventoryCriteria(sources={"apt"})), rows[:3])
        self.assertEqual(filter_inventory(rows, InventoryCriteria(sources={"deb"})),
                         [self.apt, self.java, other])
        self.assertEqual(filter_inventory(rows, InventoryCriteria(sources={"deb", "apt"})), rows)

    def test_no_manager_inferred_from_format_or_other_root(self):
        for manager in (replace(self.apt, verified=False),
                        replace(self.apt, state=InstallationState.RESIDUAL),
                        replace(self.apt, key=replace(self.apt.key, partition=replace(
                            self.apt.key.partition, environment="container")))):
            self.assertEqual(filter_inventory([manager, self.java], InventoryCriteria("java", sources={"apt"})), [])

    def test_text_matches_id_and_verified_alias(self):
        row = replace(self.java, name="Straße", verified_aliases=("Café",))
        for text in ("STRASSE", "LIBJAVA", " cafe\u0301 ", "  "):
            self.assertEqual(filter_inventory([row], InventoryCriteria(text)), [row])
        self.assertEqual(filter_inventory([replace(row, verified=False)], InventoryCriteria("café")), [])

    def test_empty_and_unfiltered(self):
        self.assertEqual(filter_inventory([], InventoryCriteria()), [])
        self.assertEqual(filter_inventory(self.rows, InventoryCriteria()), self.rows)
        self.assertEqual(filter_inventory(self.rows, InventoryCriteria(scopes={"user"}, sources={"snap"})), [])

    def test_remote_name_is_not_a_manager_and_format_is_not_a_provider(self):
        remote = replace(self.app, origin="apt")
        unknown = item("local", "deb", fmt=None)
        apt = replace(self.java, origin="APT")
        rows = [remote, unknown, apt]
        self.assertEqual(filter_inventory(rows, InventoryCriteria(sources={"APT"})), [apt])
        self.assertEqual(filter_inventory(rows, InventoryCriteria(sources={"DEB"})), [apt])

    def test_distinct_flatpak_roots_and_snap_filter(self):
        snap = item("Java IDE", "snapd", kind="Application", fmt="snap")
        system = item("Java IDE", "flatpak", "system", "Application", "flatpak")
        rows = [snap, system, self.app]
        criteria = InventoryCriteria("java", sources={"Flatpak", "Snap"}, types={"Application"})
        self.assertEqual(filter_inventory(rows, criteria), rows)
        self.assertEqual(filter_inventory(rows, replace(criteria, scopes={"user"})), [self.app])
        self.assertEqual(filter_inventory(rows, replace(criteria, sources={"Snap"})), [snap])

    def test_scoped_refresh_discovers_unseen_flatpak_and_retains_system(self):
        from unittest.mock import Mock
        from appdesk.application.ports.discovery import InventoryScope
        from appdesk.application.sources import InventorySource
        from appdesk.domain.evidence import Coverage, ReadPage

        user = Mock(partition=self.app.key.partition)
        other = item("Other", "flatpak", "system", "Application", "flatpak")
        system = Mock(partition=other.key.partition)
        old = ReadPage(system.partition, 1, "all", Coverage.COMPLETE, (other,))
        fresh = ReadPage(user.partition, 2, "all", Coverage.COMPLETE, (self.app,))
        user.discover.return_value = fresh
        root = Partition("host", "flatpak", "roots", "system")
        source = InventorySource("Flatpak", root, lambda *_: ((system, user), ()))
        criteria = InventoryCriteria("java", sources={"flatpak"}, scopes={"user"})
        result = source.scan(InventoryScope(root, 2), lambda: False, None, None, criteria, (old,))
        self.assertTrue(result.complete)
        self.assertEqual(result.records, (old, fresh))
        system.discover.assert_not_called()
        self.assertFalse(criteria.includes_partition(self.apt.key.partition))
        missing = replace(source, resolve=lambda *_: ((system,), ()))
        result = missing.scan(InventoryScope(root, 3), lambda: False, None, None, criteria, (old,))
        self.assertFalse(result.complete)
        self.assertEqual(result.records, (old,))
