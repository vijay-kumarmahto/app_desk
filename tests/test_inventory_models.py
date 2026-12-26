from dataclasses import replace
import unittest

from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState


class InventoryModelsTest(unittest.TestCase):
    def setUp(self):
        root = Partition("host", "dpkg", "system-root", "system")
        self.item = Installation(
            key=InstallKey(root, "editor", "amd64"), name="Editor", version="1",
            revision=None, origin=None, input_format="deb", software_type="app",
            scope="system", state=InstallationState.INSTALLED, verified=True, generation=3,
        )
        self.empty = ReadPage(root, 3, "all", Coverage.COMPLETE)

    def test_residual_is_not_an_installation(self):
        self.assertTrue(self.item.is_installed)
        self.assertTrue(replace(self.item, state=InstallationState.BROKEN).is_installed)
        residual = replace(self.item, state=InstallationState.RESIDUAL)
        self.assertFalse(residual.is_installed)
        self.assertTrue(residual.verified)
        self.assertEqual(residual.key.partition.provider, "dpkg")
        self.assertEqual(residual.input_format, "deb")

    def test_empty_page_does_not_imply_complete_coverage(self):
        self.assertTrue(self.empty.complete)
        for coverage, reason in ((Coverage.INACCESSIBLE, "permission denied"),
                                 (Coverage.INCOMPLETE, "timed out")):
            page = replace(self.empty, coverage=coverage, reason=reason)
            self.assertEqual(page.records, ())
            self.assertFalse(page.complete)
            self.assertEqual(page.coverage, coverage)
            self.assertEqual(page.reason, reason)
        more = replace(self.empty, coverage=Coverage.INCOMPLETE, next_cursor="next")
        self.assertFalse(more.complete)

    def test_partial_records_retain_context(self):
        page = replace(self.empty, coverage=Coverage.INCOMPLETE, records=(self.item,),
                       reason="interrupted", snapshot_token="abc", diagnostics=("retry",))
        self.assertFalse(page.complete)
        self.assertEqual(page.records[0].generation, page.generation)
        self.assertEqual(page.records[0].key.partition, page.partition)
        self.assertEqual(page.snapshot_token, "abc")
        self.assertEqual(page.diagnostics, ("retry",))

    def test_contradictory_or_unexplained_results_are_rejected(self):
        for fields in (dict(next_cursor="more"), dict(reason="failed"),
                       dict(coverage=Coverage.INCOMPLETE),
                       dict(coverage=Coverage.INACCESSIBLE, reason=" "),
                       dict(coverage=Coverage.INACCESSIBLE, reason="denied", records=(self.item,))):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(self.empty, **fields)

    def test_invalid_generations(self):
        for model in (self.item, self.empty):
            for value in (-1, True):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    replace(model, generation=value)
