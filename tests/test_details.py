from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from appdesk.application.details import DetailsService
from appdesk.domain.software import Metadata
from appdesk.infrastructure.providers.debian.details import read_details
from test_inventory_filters import item


class DetailsTest(unittest.TestCase):
    def test_details_require_key_generation_and_request(self):
        first = item("libexample")
        second = replace(first, key=replace(first.key, architecture="i386"))
        result = DetailsService().load(first, 7)
        self.assertEqual(result.metadata, Metadata())
        self.assertTrue(result.matches(first, 7))
        self.assertFalse(result.matches(second, 7))
        self.assertFalse(result.matches(replace(first, generation=2), 7))
        self.assertFalse(result.matches(first, 8))

    def test_details_native_metadata_is_architecture_specific(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        status = (Path(__file__).parent / "fixtures/debian/status").read_text()
        status = status.replace("Description: Native library",
                                "Essential: yes\nDepends: libc6 (>= 2.34) | alternative\n"
                                "Pre-Depends: base-files\nDescription: Native library")
        (directory / "status").write_text(status)
        first = replace(item("libexample"), version="1:2.0-3")
        data = read_details(first, lambda: False, directory)
        self.assertEqual(data.description, "Native library")
        self.assertEqual(data.dependencies, "libc6 (>= 2.34) | alternative")
        self.assertEqual(data.pre_dependencies, "base-files")
        self.assertIn("Essential", data.protection)
        second = replace(first, key=replace(first.key, architecture="i386"))
        alternate = read_details(second, lambda: False, directory)
        self.assertEqual(alternate.description, "Parallel library")
        self.assertIsNone(alternate.protection)
        with self.assertRaises(ValueError):
            read_details(replace(first, version="old"), lambda: False, directory)
        with self.assertRaises(ValueError):
            read_details(replace(first, key=replace(first.key, native_instance="*")), lambda: False, directory)

    def test_actions_require_exact_key_and_never_enable_management(self):
        from appdesk.application.details import QuickAction, actions_for

        row = replace(item("system"), verified=False, metadata=Metadata(protection="Essential"))
        other = replace(row.key, architecture="i386")
        self.assertEqual(actions_for(row.key, {row.key: row}), (QuickAction.DETAILS,))
        self.assertEqual(actions_for(other, {row.key: row}), ())
        self.assertEqual(actions_for(other, {other: row}), ())
