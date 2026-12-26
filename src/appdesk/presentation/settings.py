"""Shared appearance control for the toolbar and settings dialog."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk


class ThemeButton(Gtk.Button):
    def __init__(self, preferences):
        super().__init__()
        self.preferences = preferences
        self._apply(preferences.load_dark())
        self.connect("clicked", lambda *_: self.change(not self.dark))

    def _apply(self, dark):
        self.dark = dark
        scheme = Adw.ColorScheme.FORCE_DARK if dark else Adw.ColorScheme.FORCE_LIGHT
        Adw.StyleManager.get_default().set_color_scheme(scheme)
        self.set_icon_name("weather-clear-symbolic" if dark else "weather-clear-night-symbolic")
        self.set_tooltip_text("Switch to light mode" if dark else "Switch to dark mode")

    def change(self, dark):
        self._apply(dark)
        try:
            self.preferences.save_dark(dark)
        except OSError:
            dialog = Adw.AlertDialog(heading="Couldn’t save the theme",
                                     body="The change applies to this session only.")
            dialog.add_response("close", "Close")
            dialog.present(self.get_root())

    def show_settings(self, button):
        dialog = Adw.AlertDialog(heading="Settings")
        row = Adw.SwitchRow(title="Dark mode", active=self.dark)
        row.connect("notify::active", lambda switch, _: self.change(switch.get_active()))
        group = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        group.add_css_class("boxed-list")
        group.append(row)
        dialog.set_extra_child(group)
        dialog.add_response("close", "Close")
        dialog.present(button.get_root())
