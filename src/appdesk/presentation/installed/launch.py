"""Keep read-only route checks separate from explicit user dispatch."""

from gi.repository import Adw, Gio

from appdesk.application.details import QuickAction
from appdesk.application.ports.desktop import LaunchResult, LaunchStatus
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage


class OpenController:
    def __init__(self, service, jobs, notifications, drawer, dispatch):
        self.service = service
        self.jobs = jobs
        self.notifications = notifications
        self.drawer = drawer
        self.dispatch = dispatch
        self.item = self.route = self.pending = None
        drawer.open_button.connect("clicked", self._clicked)

    def _clicked(self, *_):
        if self.drawer.item:
            self.dispatch(self.drawer.item.key, QuickAction.OPEN, self.route)

    def sync(self, items, stale):
        current = self.service.candidate(items, stale) if self.service else None
        if current == self.item:
            self.update_button()
            return
        self.jobs.detach("open-route")
        if self.pending:
            self.pending.cancel()
        self.item, self.route = current, None
        self.update_button()
        if current is None:
            return
        scope = InventoryScope(current.key.partition, current.generation, "open-route")
        service = self.service

        def read(request):
            route = service.resolve(current, request.cancelled)
            return ReadPage(scope.partition, scope.generation, scope.predicate,
                            Coverage.COMPLETE, (route,) if route else ())

        def receive(request, page):
            if self.item == current and page.complete and page.records:
                self.route = page.records[0]
                self.update_button()

        self.jobs.submit("open-route", scope, read, receive, timeout_ms=4000)

    def update_button(self):
        available = self.route is not None and self.drawer.item == self.item
        self.drawer.open_button.set_visible(available)
        self.drawer.open_button.set_sensitive(self.pending is None)
        self.drawer.open_reason.set_visible(not available)

    def submit(self, key, route):
        if self.pending:
            return
        if route is None or route != self.route or key != route.key:
            self.notifications.add_toast(Adw.Toast(title="Launch target changed. Refresh to check again."))
            return
        service, item = self.service, self.item
        self.pending = token = Gio.Cancellable()
        self.update_button()
        result = None

        def worker(task, *_):
            nonlocal result
            try:
                result = service.open(item, route, token.is_cancelled)
            except Exception:
                result = LaunchResult(key, LaunchStatus.REJECTED, "Unable to open this installation.")
            finally:
                task.return_boolean(True)

        def finished(*_):
            self.pending = None
            self.update_button()
            if token.is_cancelled() or self.route != route:
                return
            toast = Adw.Toast(title=result.reason, use_markup=False)
            if result.status in (LaunchStatus.TIMED_OUT, LaunchStatus.REJECTED):
                toast.set_button_label("Retry")
                toast.connect("button-clicked", lambda *_: self.dispatch(key, QuickAction.OPEN, route))
            elif result.status is LaunchStatus.BLOCKED:
                self.route = None
                self.update_button()
            self.notifications.add_toast(toast)

        # A submitted launch can succeed even if the window closes. Never
        # report a reader timeout as a failed launch or retry automatically.
        Gio.Task.new(None, token, finished, None).run_in_thread(worker)
