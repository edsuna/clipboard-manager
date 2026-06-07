"""Settings dialog for editing configuration."""

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from ..config import config


class SettingsDialog(Adw.Window):
    def __init__(self, parent, **kwargs):
        super().__init__(**kwargs)
        self._parent = parent

        self.set_title("Settings")
        self.set_default_size(400, -1)
        self.set_resizable(False)
        self.set_modal(True)
        self.set_transient_for(parent)

        # Main layout
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_content(vbox)

        # Header bar
        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(True)
        header.set_show_start_title_buttons(True)
        vbox.append(header)

        # Preferences group
        clamp = Adw.Clamp()
        clamp.set_maximum_size(400)
        clamp.set_margin_top(12)
        clamp.set_margin_bottom(12)
        clamp.set_margin_start(12)
        clamp.set_margin_end(12)

        prefs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

        # -- Hotkey setting --
        hotkey_group = Adw.PreferencesGroup()
        hotkey_group.set_title("Keyboard Shortcut")
        hotkey_group.set_description("pynput format, e.g. &lt;ctrl&gt;+&lt;alt&gt;+d")

        self._hotkey_row = Adw.EntryRow()
        self._hotkey_row.set_title("Hotkey")
        self._hotkey_row.set_text(config.hotkey)
        hotkey_group.add(self._hotkey_row)
        prefs_box.append(hotkey_group)

        # -- Max entries setting --
        entries_group = Adw.PreferencesGroup()
        entries_group.set_title("Storage")

        self._max_entries_row = Adw.SpinRow.new_with_range(10, 10000, 10)
        self._max_entries_row.set_title("Max entries")
        self._max_entries_row.set_value(config.max_entries)
        entries_group.add(self._max_entries_row)
        prefs_box.append(entries_group)

        clamp.set_child(prefs_box)
        vbox.append(clamp)

        # Info banner
        info_label = Gtk.Label(label="Changes take effect after restart")
        info_label.add_css_class("dim-label")
        info_label.add_css_class("caption")
        info_label.set_margin_top(4)
        info_label.set_margin_bottom(8)
        vbox.append(info_label)

        # Save / Cancel buttons
        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        button_box.set_halign(Gtk.Align.END)
        button_box.set_margin_end(12)
        button_box.set_margin_bottom(12)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.connect("clicked", lambda _: self.close())
        button_box.append(cancel_btn)

        save_btn = Gtk.Button(label="Save")
        save_btn.add_css_class("suggested-action")
        save_btn.connect("clicked", self._on_save)
        button_box.append(save_btn)

        vbox.append(button_box)

    def _on_save(self, button):
        """Save settings to config file."""
        config.hotkey = self._hotkey_row.get_text().strip()
        config.max_entries = int(self._max_entries_row.get_value())
        config.save()
        self.close()
