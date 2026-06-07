"""Popup window for clipboard manager."""

import logging
import time

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from ..db import ClipboardDB
from ..paste import paste_entry
from .entry_row import create_entry_row
from .settings_dialog import SettingsDialog

log = logging.getLogger(__name__)

WINDOW_WIDTH = 600
WINDOW_HEIGHT = 500
MARGIN = 8  # gap from screen edge


class ClipboardWindow(Adw.Window):
    def __init__(self, db: ClipboardDB, monitor=None, app=None, **kwargs):
        super().__init__(**kwargs)
        self.db = db
        self.monitor = monitor
        self._app = app
        self._entries = []
        self._positioned = False
        self._hide_timeout_id = None
        self._settings_open = False
        self._show_time = 0.0

        self.set_default_size(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_modal(True)
        self.set_deletable(False)
        # Skip taskbar/pager so it behaves like a popup, not a regular window
        self.connect("realize", self._skip_taskbar)
        if app:
            self.set_application(app)

        # Main layout
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_content(vbox)

        # Header bar with menu
        header = self._build_header()
        vbox.append(header)

        # Search
        search_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        search_box.set_margin_start(8)
        search_box.set_margin_end(8)
        search_box.set_margin_bottom(4)

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Search clipboard history...")
        self._search_entry.connect("search-changed", self._on_search_changed)
        search_box.append(self._search_entry)
        vbox.append(search_box)

        # Scrolled list
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.set_activate_on_single_click(True)
        self._listbox.add_css_class("boxed-list")
        self._listbox.connect("row-activated", self._on_row_activated)
        scrolled.set_child(self._listbox)
        vbox.append(scrolled)

        # Status bar
        self._status = Gtk.Label()
        self._status.add_css_class("dim-label")
        self._status.add_css_class("caption")
        self._status.set_margin_top(4)
        self._status.set_margin_bottom(4)
        vbox.append(self._status)

        # Key controller for the window — capture phase so we see
        # Up/Down before the search entry consumes them
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        # Auto-hide on focus loss
        self.connect("notify::is-active", self._on_active_changed)

        # Apply custom CSS
        self._apply_css()

    def _build_header(self):
        """Build a compact header bar with hamburger menu."""
        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(False)
        header.set_show_start_title_buttons(False)
        header.set_title_widget(Gtk.Label(label="Clipboard Manager"))

        # Menu model
        menu = Gio.Menu()
        menu.append("Edit Settings", "win.edit-settings")
        menu.append("Quit", "win.quit-app")

        # Menu button
        menu_button = Gtk.MenuButton()
        menu_button.set_icon_name("open-menu-symbolic")
        menu_button.set_menu_model(menu)
        header.pack_end(menu_button)

        # Action group for window-scoped actions
        action_group = Gio.SimpleActionGroup()

        edit_action = Gio.SimpleAction.new("edit-settings", None)
        edit_action.connect("activate", self._on_edit_settings)
        action_group.add_action(edit_action)

        quit_action = Gio.SimpleAction.new("quit-app", None)
        quit_action.connect("activate", self._on_quit)
        action_group.add_action(quit_action)

        self.insert_action_group("win", action_group)

        return header

    def _apply_css(self):
        css = b"""
        window {
            border-radius: 12px;
            border: 1px solid alpha(@borders, 0.7);
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def toggle(self):
        """Toggle window visibility."""
        if self.get_visible():
            self.set_visible(False)
        else:
            self.show_popup()

    def show_popup(self):
        """Show the popup at top-right of screen."""
        self._show_time = time.monotonic()
        self._refresh_list()
        self.set_visible(True)
        self.present()
        # Position after present so the surface exists
        GLib.idle_add(self._position_top_right)
        self._search_entry.set_text("")
        self._search_entry.grab_focus()
        # Select first row
        first = self._listbox.get_row_at_index(0)
        if first:
            self._listbox.select_row(first)

    def _skip_taskbar(self, widget):
        """Set hints so the window doesn't appear in taskbar/dock."""
        self._positioned = False
        try:
            from gi.repository import GdkX11
            surface = self.get_surface()
            if isinstance(surface, GdkX11.X11Surface):
                surface.set_skip_taskbar_hint(True)
                surface.set_skip_pager_hint(True)
        except Exception:
            pass

    def _position_top_right(self):
        """Position window at top-right corner using X11."""
        surface = self.get_surface()
        if surface is None:
            return GLib.SOURCE_REMOVE

        display = Gdk.Display.get_default()
        monitors = display.get_monitors()
        if monitors.get_n_items() == 0:
            return GLib.SOURCE_REMOVE

        monitor = monitors.get_item(0)
        geom = monitor.get_geometry()

        x = geom.x + geom.width - WINDOW_WIDTH - MARGIN
        y = geom.y + MARGIN

        try:
            from gi.repository import GdkX11
            if isinstance(surface, GdkX11.X11Surface):
                xid = surface.get_xid()
                from Xlib import display as xdisplay, X
                from Xlib.protocol import event as xevent
                xdisp = xdisplay.Display()
                xwin = xdisp.create_resource_object("window", xid)
                xwin.configure(x=x, y=y, stack_mode=X.Above)
                xwin.raise_window()
                # Ask WM to activate/focus this window
                net_active = xdisp.intern_atom("_NET_ACTIVE_WINDOW")
                root = xdisp.screen().root
                root.send_event(
                    xevent.ClientMessage(
                        window=xwin,
                        client_type=net_active,
                        data=(32, [1, X.CurrentTime, 0, 0, 0]),
                    ),
                    event_mask=X.SubstructureRedirectMask
                    | X.SubstructureNotifyMask,
                )
                xdisp.flush()
                self._positioned = True
        except Exception:
            log.debug("Could not position window at top-right", exc_info=True)

        return GLib.SOURCE_REMOVE

    def _refresh_list(self, search_query: str = ""):
        """Reload the list from database."""
        while True:
            row = self._listbox.get_row_at_index(0)
            if row is None:
                break
            self._listbox.remove(row)

        if search_query.strip():
            self._entries = self.db.search(search_query)
        else:
            self._entries = self.db.get_all(limit=_config_max_entries())

        for entry in self._entries:
            row_widget = create_entry_row(entry)
            self._listbox.append(row_widget)

        count = len(self._entries)
        self._status.set_text(f"{count} entries")

    def _on_search_changed(self, search_entry):
        """Handle search text changes."""
        query = search_entry.get_text()
        self._refresh_list(query)
        first = self._listbox.get_row_at_index(0)
        if first:
            self._listbox.select_row(first)

    def _on_row_activated(self, listbox, row):
        """Handle row activation (click or Enter)."""
        idx = row.get_index()
        if 0 <= idx < len(self._entries):
            entry = self._entries[idx]
            # Move entry to top of history by updating its timestamp
            self.db.conn.execute(
                "UPDATE entries SET created_at = CURRENT_TIMESTAMP WHERE id = ?",
                (entry["id"],),
            )
            self.db.conn.commit()
            self.set_visible(False)
            paste_entry(entry, self.monitor)

    def _on_key_pressed(self, controller, keyval, keycode, state):
        """Handle key presses."""
        if keyval == Gdk.KEY_Escape:
            self.set_visible(False)
            return True
        elif keyval == Gdk.KEY_Down:
            self._move_selection(1)
            return True
        elif keyval == Gdk.KEY_Up:
            self._move_selection(-1)
            return True
        elif keyval == Gdk.KEY_Delete:
            row = self._listbox.get_selected_row()
            if row:
                idx = row.get_index()
                if 0 <= idx < len(self._entries):
                    entry = self._entries[idx]
                    self.db.delete(entry["id"])
                    self._refresh_list(self._search_entry.get_text())
            return True
        elif keyval == Gdk.KEY_Return or keyval == Gdk.KEY_KP_Enter:
            row = self._listbox.get_selected_row()
            if row:
                self._on_row_activated(self._listbox, row)
            return True
        elif keyval == Gdk.KEY_p and (state & Gdk.ModifierType.CONTROL_MASK):
            row = self._listbox.get_selected_row()
            if row:
                idx = row.get_index()
                if 0 <= idx < len(self._entries):
                    self.db.toggle_pin(self._entries[idx]["id"])
                    self._refresh_list(self._search_entry.get_text())
            return True
        return False

    def _move_selection(self, direction):
        """Move listbox selection up (-1) or down (+1)."""
        row = self._listbox.get_selected_row()
        if row is None:
            target = self._listbox.get_row_at_index(0)
        else:
            target = self._listbox.get_row_at_index(row.get_index() + direction)
        if target:
            self._listbox.select_row(target)
            target.grab_focus()
            self._search_entry.grab_focus()

    def _on_active_changed(self, window, pspec):
        """Hide window when it loses focus, but not if a menu popover is open."""
        if self.is_active():
            # Focus returned — cancel any pending hide
            if self._hide_timeout_id:
                GLib.source_remove(self._hide_timeout_id)
                self._hide_timeout_id = None
            return
        # Don't auto-hide within 600ms of showing (focus may still be transferring)
        if time.monotonic() - self._show_time < 0.6:
            return
        if self.get_visible():
            # Delay hiding so that menu popover clicks don't dismiss the window.
            # If focus returns within the grace period, cancel the hide.
            if self._hide_timeout_id:
                GLib.source_remove(self._hide_timeout_id)
            self._hide_timeout_id = GLib.timeout_add(150, self._delayed_hide)

    def _delayed_hide(self):
        """Actually hide the window if it's still inactive."""
        self._hide_timeout_id = None
        if self._settings_open:
            return GLib.SOURCE_REMOVE
        if not self.is_active() and self.get_visible():
            self.set_visible(False)
        return GLib.SOURCE_REMOVE

    def _on_edit_settings(self, action, param):
        """Open settings dialog."""
        self._settings_open = True
        dialog = SettingsDialog(parent=self)
        dialog.connect("close-request", self._on_settings_closed)
        dialog.present()

    def _on_settings_closed(self, dialog):
        """Re-enable auto-hide after settings dialog closes."""
        self._settings_open = False
        return False

    def _on_quit(self, action, param):
        """Quit the application."""
        if self._app:
            self._app.quit()


def _config_max_entries():
    from ..config import config
    return config.max_entries
