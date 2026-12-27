import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.identity import Partition
from appdesk.domain.software import InstallationState
from appdesk.infrastructure.providers.debian.dpkg_inventory import QUERY_FORMAT, parse_record
from appdesk.infrastructure.providers.debian.probe import DPKG_QUERY, probe_dpkg


FIXTURE = Path(__file__).parent / "fixtures" / "debian"


class DpkgInventoryTest(unittest.TestCase):
    def setUp(self):
        self.scope = InventoryScope(Partition("fixture", "dpkg", "system", "system"), 7)

    @unittest.skipUnless(DPKG_QUERY.is_file(), "requires native dpkg-query")
    def test_capture_matches_native_query_without_apt(self):
        with patch.dict(os.environ, {"PATH": "", "LC_ALL": "C"}, clear=True):
            self.assertTrue(probe_dpkg(database=FIXTURE))
            output = subprocess.check_output(
                [DPKG_QUERY, f"--admindir={FIXTURE.resolve()}", "-W", "-f=" + QUERY_FORMAT],
                text=True, timeout=5,
            )
        self.assertEqual(sorted(output.splitlines()), sorted((FIXTURE / "query.tsv").read_text().splitlines()))

    def test_probe_requires_executable_and_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tool = root / "dpkg-query"
            self.assertFalse(probe_dpkg(executable=tool, database=FIXTURE))
            tool.touch()
            self.assertFalse(probe_dpkg(executable=tool, database=FIXTURE))
            tool.chmod(0o700)
            self.assertFalse(probe_dpkg(executable=tool, database=root))

    def test_captured_identities_and_states(self):
        rows = [parse_record(line, self.scope) for line in (FIXTURE / "query.tsv").read_text().splitlines()]
        self.assertEqual(len({row.key for row in rows}), 5)
        for row in rows:
            self.assertEqual(row.key.partition, self.scope.partition)
            self.assertEqual(row.generation, 7)
            self.assertEqual(row.key.native_instance, row.name)
        libs = [row for row in rows if row.name == "libexample"]
        self.assertEqual({row.key.architecture for row in libs}, {"amd64", "i386"})
        for row in libs:
            self.assertEqual(row.state, InstallationState.INSTALLED)
            self.assertEqual(row.version, "1:2.0-3")
        packages = {row.name: row for row in rows}
        self.assertEqual(packages["old-editor"].state, InstallationState.RESIDUAL)
        self.assertFalse(packages["old-editor"].is_installed)
        self.assertEqual(packages["old-editor"].key.architecture, "all")
        for name in ("interrupted", "damaged"):
            self.assertEqual(packages[name].state, InstallationState.BROKEN)

    def test_current_state_is_independent_of_requested_removal(self):
        row = parse_record("editor\tamd64\tdeinstall ok installed\t2", self.scope)
        self.assertTrue(row.is_installed)
        self.assertIsNone(parse_record("editor\t\tpurge ok not-installed\t", self.scope))

    def test_malformed_data_cannot_be_silently_dropped(self):
        for line in ("truncated", "editor\t\tinstall ok installed\t1",
                     "editor\tamd64\tinstall ok unexpected\t1",
                     "editor:amd64\ti386\tinstall ok installed\t1"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_record(line, self.scope)

    @unittest.skipUnless(DPKG_QUERY.is_file(), "requires native dpkg-query")
    def test_bounded_native_read(self):
        from appdesk.domain.evidence import Coverage
        from appdesk.infrastructure.providers.debian.dpkg_inventory import DpkgReader

        result = DpkgReader(FIXTURE.resolve()).inventory(self.scope, None)
        self.assertTrue(result.complete, result.reason)
        self.assertEqual(len(result.records), 5)
        for limits in ({"timeout": 0}, {"max_bytes": 8}):
            with self.subTest(limits=limits):
                page = DpkgReader(FIXTURE.resolve(), **limits).inventory(self.scope, None)
                self.assertEqual(page.coverage, Coverage.INCOMPLETE)
                self.assertTrue(page.reason)
        with tempfile.TemporaryDirectory() as directory:
            page = DpkgReader(Path(directory)).inventory(self.scope, None)
            self.assertEqual(page.coverage, Coverage.INACCESSIBLE)

    @unittest.skipUnless(DPKG_QUERY.is_file(), "requires native dpkg-query")
    def test_exact_byte_limit_and_cancellation(self):
        from dataclasses import replace
        from appdesk.domain.evidence import Coverage
        from appdesk.infrastructure.providers.debian.dpkg_inventory import DpkgReader

        size = (FIXTURE / "query.tsv").stat().st_size
        for limit in (size - 1, size, size + 1):
            with self.subTest(limit=limit):
                page = DpkgReader(FIXTURE.resolve(), max_bytes=limit).inventory(self.scope, None)
                self.assertEqual(page.complete, limit >= size)
        scope = replace(self.scope, cancelled=lambda: True)
        page = DpkgReader(FIXTURE.resolve()).inventory(scope, None)
        self.assertEqual(page.coverage, Coverage.INCOMPLETE)
        self.assertIn("cancelled", page.reason)

    def test_cancel_during_last_record(self):
        from dataclasses import replace
        from threading import Event
        from appdesk.domain.evidence import Coverage
        from appdesk.infrastructure.providers.debian import dpkg_inventory

        stop = Event()
        scope = replace(self.scope, cancelled=stop.is_set)
        reader = dpkg_inventory.DpkgReader(FIXTURE)

        def decode(line, scope):
            stop.set()
            return parse_record(line, scope)

        with patch.object(reader, "_query", return_value="ab\tamd64\tinstall ok installed\t1\n"), \
                patch.object(dpkg_inventory, "parse_record", decode):
            page = reader.inventory(scope, None)
        self.assertEqual(page.coverage, Coverage.INCOMPLETE)

    def test_section_evidence_drives_type(self):
        for section, expected in (("libs", "Library"), ("universe/libdevel", "Library"),
                                  ("devel", "Development tool"), ("", "System package"),
                                  ("misc", "System package")):
            with self.subTest(section=section):
                row = parse_record(f"libname\tall\tinstall ok installed\t1\t{section}", self.scope)
                self.assertEqual(row.software_type, expected)
