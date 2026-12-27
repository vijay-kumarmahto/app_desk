from dataclasses import replace
import unittest

from appdesk.application.inventory import read_inventory
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState


class FixtureReader:
    """Only the inventory port is needed. Unexpected requests fail the test."""

    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def inventory(self, scope, cursor):
        self.calls.append((scope, cursor))
        return self.pages[cursor]


class InventoryContractTest(unittest.TestCase):
    def setUp(self):
        root = Partition("host", "dpkg", "system-root", "system")
        self.scope = InventoryScope(root, 3)
        self.empty = ReadPage(root, 3, "all", Coverage.COMPLETE)
        self.item = Installation(
            key=InstallKey(root, "editor", "amd64"), name="Editor", version="1",
            revision=None, origin=None, input_format="deb", software_type="app",
            scope="system", state=InstallationState.INSTALLED, verified=True, generation=3,
        )
        self.first = replace(self.empty, coverage=Coverage.INCOMPLETE,
                             records=(self.item,), next_cursor="a")

    def test_terminal_results(self):
        for page in (self.empty, replace(self.empty, coverage=Coverage.INACCESSIBLE,
                                         reason="permission denied"),
                     replace(self.first, next_cursor=None, reason="interrupted")):
            with self.subTest(coverage=page.coverage):
                self.assertEqual(read_inventory(FixtureReader({None: page}), self.scope), page)

    def test_empty_middle_page_and_duplicate_do_not_end_scan(self):
        other = replace(self.item, key=replace(self.item.key, native_instance="viewer"))
        middle = replace(self.first, records=(), next_cursor="b", diagnostics=("retry",))
        last = replace(self.empty, records=(self.item, other))
        reader = FixtureReader({None: self.first, "a": middle, "b": last})
        result = read_inventory(reader, self.scope)
        self.assertEqual(reader.calls, [(self.scope, c) for c in (None, "a", "b")])
        self.assertEqual(result, replace(last, diagnostics=("retry",)))

    def test_cursor_cycle_stops_before_reissuing_request(self):
        reader = FixtureReader({None: self.first, "a": replace(self.first, next_cursor="b"),
                                "b": self.first})
        result = read_inventory(reader, self.scope)
        self.assertEqual(len(reader.calls), 3)
        self.assertEqual(result.coverage, Coverage.INCOMPLETE)
        self.assertIn("Repeated", result.reason)
        self.assertIsNone(result.next_cursor)
        self.assertEqual(result.records, (self.item,))

    def test_page_budget(self):
        reader = FixtureReader({None: self.first})
        result = read_inventory(reader, self.scope, max_pages=1)
        self.assertFalse(result.complete)
        self.assertIn("limit", result.reason)

    def test_invalid_continuation_cannot_complete_scan(self):
        for changes in (dict(generation=2), dict(predicate="other"),
                        dict(partition=replace(self.scope.partition, root_id="other")),
                        dict(snapshot_token="changed"),
                        dict(records=(replace(self.item, generation=2),)),
                        dict(records=(replace(self.item, version="2"),)),
                        dict(coverage=Coverage.INACCESSIBLE, reason="access lost")):
            with self.subTest(changes=changes):
                reader = FixtureReader({None: self.first, "a": replace(self.empty, **changes)})
                result = read_inventory(reader, self.scope)
                self.assertEqual(result.coverage, Coverage.INCOMPLETE)
                self.assertTrue(result.reason)
                self.assertEqual(result.records, (self.item,))

    def test_cancellation_stops_before_next_page(self):
        reader = FixtureReader({None: self.first})
        page = read_inventory(reader, self.scope, cancelled=lambda: bool(reader.calls))
        self.assertEqual(page.coverage, Coverage.INCOMPLETE)
        self.assertEqual(page.records, (self.item,))
        self.assertIn("cancelled", page.reason)

    def test_cancellation_during_terminal_page(self):
        reader = FixtureReader({None: self.empty})
        page = read_inventory(reader, self.scope, cancelled=lambda: bool(reader.calls))
        self.assertEqual(page.coverage, Coverage.INCOMPLETE)
        self.assertIn("cancelled", page.reason)
