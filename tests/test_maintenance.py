from dataclasses import replace
import unittest
from unittest.mock import Mock

from appdesk.application.details import actions_for, QuickAction
from appdesk.application.maintenance import MaintenanceService
from appdesk.application.ports.desktop import LaunchRoute, LaunchStatus
from test_inventory_filters import item


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.service = MaintenanceService(Mock())
        self.editor = replace(item("editor", kind="Application"), verified_aliases=("editor.desktop",))
        self.route = LaunchRoute(self.editor.key, 1, 1000, (1, 2, 3), (4, 5, 6))

    def test_ambiguous_stale_and_nonlaunchable(self):
        editor = self.editor
        other = replace(editor, key=replace(editor.key, architecture="i386"))
        self.assertIsNone(self.service.candidate([editor, other], set()))
        self.assertIsNone(self.service.candidate([editor], {editor.key}))
        for row in (replace(editor, verified_aliases=()), replace(editor, verified=False)):
            self.assertIsNone(self.service.candidate([row], set()))
            self.assertEqual(actions_for(row.key, {row.key: row}, self.route), (QuickAction.DETAILS,))
        self.service.launcher.launch.assert_not_called()

    def test_wrong_copy_and_old_generation_never_dispatch(self):
        editor = self.editor
        for route in (replace(self.route, generation=0),
                      replace(self.route, key=replace(editor.key, architecture="i386"))):
            self.service.launcher.resolve.return_value = route
            self.assertIsNone(self.service.resolve(editor, lambda: False))
            self.assertEqual(actions_for(editor.key, {editor.key: editor}, route), (QuickAction.DETAILS,))
            result = self.service.open(editor, route, lambda: False)
            self.assertEqual(result.status, LaunchStatus.BLOCKED)
        self.service.launcher.launch.assert_not_called()
