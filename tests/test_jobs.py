from dataclasses import replace
from threading import Event, get_ident
from time import monotonic
import unittest

from gi.repository import GLib

from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import Partition
from appdesk.presentation.jobs import ReadJobs


def until(condition):
    loop = GLib.MainLoop()
    deadline = monotonic() + 3

    def check():
        if condition() or monotonic() >= deadline:
            loop.quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    GLib.timeout_add(5, check)
    loop.run()
    if not condition():
        raise AssertionError("main loop condition timed out")


class JobsTest(unittest.TestCase):
    def setUp(self):
        self.scope = InventoryScope(Partition("host", "dpkg", "system", "system"), 1)
        self.jobs = ReadJobs(2)
        self.results = []
        self.started = Event()
        self.release = Event()
        self.addCleanup(self.release.set)

    def read(self, request):
        return ReadPage(request.scope.partition, request.scope.generation, "all", Coverage.COMPLETE)

    def stall(self, request):
        self.worker_thread = get_ident()
        self.started.set()
        self.release.wait(4)
        return self.read(request)

    def submit(self, read, generation=1, timeout=3000, view="installed"):
        return self.jobs.submit(view, replace(self.scope, generation=generation), read,
                                lambda req, page: self.results.append((req, page, get_ident())),
                                timeout_ms=timeout)

    def test_superseded_read_finishes_last(self):
        old = self.submit(self.stall)
        until(self.started.is_set)
        new = self.submit(self.read, 2)
        until(lambda: self.results)
        self.assertNotEqual(self.worker_thread, get_ident())
        self.assertTrue(old.cancelled())
        self.assertGreater(new.request_id, old.request_id)
        self.release.set()
        until(lambda: self.jobs._running == 0)
        self.assertEqual(self.results, [(new, self.read(new), get_ident())])

    def test_deadline_is_terminal_even_for_uncooperative_reader(self):
        request = self.submit(self.stall, timeout=100)
        until(lambda: self.results)
        self.assertTrue(request.cancelled())
        self.assertEqual(self.results[0][1].coverage, Coverage.INCOMPLETE)
        self.assertIn("timed out", self.results[0][1].reason)
        self.release.set()
        until(lambda: self.jobs._running == 0)
        self.assertEqual(len(self.results), 1)

    def test_bounded_queue_coalesces_and_detaches(self):
        self.jobs = ReadJobs(1)
        self.submit(self.stall)
        until(self.started.is_set)
        calls = []
        waiting = self.submit(lambda req: calls.append(req), view="other")
        latest = self.submit(self.read, view="other")
        self.assertTrue(waiting.cancelled())
        self.jobs.detach("installed")
        self.release.set()
        until(lambda: self.jobs._running == 0)
        self.assertEqual(calls, [])
        self.assertEqual(self.results, [(latest, self.read(latest), get_ident())])

    def test_invalid_results_and_failures_are_incomplete(self):
        for read in (lambda req: replace(self.read(req), generation=9),
                     lambda req: 1 / 0):
            self.submit(read)
            until(lambda: self.jobs._running == 0)
            self.assertEqual(self.results[-1][1].coverage, Coverage.INCOMPLETE)
