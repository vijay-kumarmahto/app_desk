"""Submit inventory work from the GTK thread and deliver on its main context."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from time import monotonic

from gi.repository import Gio, GLib

from appdesk.application.ports.discovery import InventoryScope
from appdesk.application.ports.desktop import LaunchRoute
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import Partition
from appdesk.domain.software import Installation
from appdesk.application.sources import InventoryPage
from appdesk.application.details import DetailsModel


@dataclass(frozen=True, slots=True)
class ReadRequest:
    view: str
    request_id: int
    scope: InventoryScope
    deadline: float
    cancellable: Gio.Cancellable

    def cancelled(self) -> bool:
        return self.cancellable.is_cancelled() or monotonic() >= self.deadline

    def incomplete(self, reason: str) -> ReadPage[Installation]:
        return ReadPage(self.scope.partition, self.scope.generation, self.scope.predicate,
                        Coverage.INCOMPLETE, reason=reason)


type JobResult = ReadPage[Installation] | ReadPage[InventoryPage] | ReadPage[DetailsModel] | ReadPage[LaunchRoute]
type Reader = Callable[[ReadRequest], JobResult]
type Receiver = Callable[[ReadRequest, JobResult], None]
type Key = tuple[str, Partition]


@dataclass
class _Job:
    request: ReadRequest
    read: Reader
    receive: Receiver
    timer: int = 0


class ReadJobs:
    """One dispatcher per shell. Call submit and detach only on the GUI thread."""

    def __init__(self, max_running: int = 10):
        if max_running < 1:
            raise ValueError("max_running must be positive")
        self._limit = max_running
        self._running = 0
        self._ids = count(1)
        self._latest: dict[Key, _Job] = {}
        self._waiting: dict[Key, _Job] = {}

    def submit(self, view: str, scope: InventoryScope, read: Reader, receive: Receiver,
               *, timeout_ms: int) -> ReadRequest:
        if not 0 < timeout_ms <= 2**32 - 1:
            raise ValueError("timeout_ms must be a positive GLib interval")
        key = view, scope.partition
        self._cancel(key)
        request = ReadRequest(view, next(self._ids), scope, monotonic() + timeout_ms / 1000,
                              Gio.Cancellable())
        job = _Job(request, read, receive)
        self._latest[key] = self._waiting[key] = job
        job.timer = GLib.timeout_add(timeout_ms, self._expire, key, job)
        self._dispatch()
        return request

    def detach(self, view: str) -> None:
        for key in tuple(self._latest):
            if key[0] == view:
                self._cancel(key)

    def _cancel(self, key):
        job = self._latest.pop(key, None)
        self._waiting.pop(key, None)
        if job:
            GLib.source_remove(job.timer)
            job.request.cancellable.cancel()

    def _expire(self, key, job):
        if self._latest.get(key) is job:
            del self._latest[key]
            self._waiting.pop(key, None)
            job.request.cancellable.cancel()
            job.receive(job.request, job.request.incomplete("Read timed out. Retry the scan."))
        return GLib.SOURCE_REMOVE

    def _dispatch(self):
        while self._waiting and self._running < self._limit:
            key = next(iter(self._waiting))
            job = self._waiting.pop(key)
            self._running += 1
            self._start(key, job.request, job.read)

    def _start(self, key, request, read):
        # Keep the view callback on the main thread, outside the worker closure.
        result = None

        def worker(task, *_):
            nonlocal result
            try:
                if not request.cancelled():
                    result = read(request)
            except Exception:
                result = request.incomplete("Reader failed. Retry the scan.")
            finally:
                task.return_boolean(True)

        def finished(*_):
            self._running -= 1
            self._dispatch()
            job = self._latest.get(key)
            if job is None or job.request is not request:
                return
            GLib.source_remove(job.timer)
            if monotonic() >= request.deadline:
                self._expire(key, job)
                return
            del self._latest[key]
            if request.cancelled():
                return
            scope = request.scope
            page = result
            if (not isinstance(page, ReadPage) or page.generation != scope.generation
                    or page.partition != scope.partition or page.predicate != scope.predicate):
                page = request.incomplete("Reader returned a mismatched result.")
            job.receive(request, page)

        task = Gio.Task.new(None, request.cancellable, finished, None)
        task.run_in_thread(worker)
