"""Main application: Adw.Application lifecycle."""

import logging
import os
import signal
import sys

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib

from .clipboard_monitor import ClipboardMonitor
from .config import config
from .db import ClipboardDB
from .hotkey import HotkeyManager
from .indicator import TrayIndicator
from .ui.window import ClipboardWindow

log = logging.getLogger(__name__)

APP_ID = "com.github.davids.clipman"


def _pid_file() -> str:
    return os.path.join(GLib.get_user_runtime_dir(), "clipboard_manager.pid")


def _kill_existing():
    """If a previous instance is running, terminate it."""
    pidfile = _pid_file()
    if not os.path.exists(pidfile):
        return
    try:
        with open(pidfile) as f:
            old_pid = int(f.read().strip())
        if old_pid == os.getpid():
            return
        os.kill(old_pid, signal.SIGTERM)
        log.info("Sent SIGTERM to previous instance (pid %d)", old_pid)
        # Wait briefly for it to exit
        import time
        for _ in range(20):
            try:
                os.kill(old_pid, 0)
                time.sleep(0.05)
            except OSError:
                break
    except (ValueError, OSError):
        pass
    try:
        os.unlink(pidfile)
    except OSError:
        pass


def _write_pid():
    pidfile = _pid_file()
    with open(pidfile, "w") as f:
        f.write(str(os.getpid()))


def _remove_pid():
    try:
        os.unlink(_pid_file())
    except OSError:
        pass


class ClipboardManagerApp(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self.db = None
        self.monitor = None
        self.hotkey_manager = None
        self.indicator = None
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)

        _write_pid()

        # Load config and init database
        config.load()
        self.db = ClipboardDB()
        self.db.init_db()
        log.info("Database initialized at %s", config.db_path)

        # Start clipboard monitor
        self.monitor = ClipboardMonitor(self.db)
        self.monitor.start()

        # Register global hotkey
        self.hotkey_manager = HotkeyManager(config.hotkey, self._on_hotkey)
        self.hotkey_manager.start()

        # System tray indicator
        self.indicator = TrayIndicator(
            on_toggle=self._on_hotkey,
            on_settings=self._on_open_settings,
            on_quit=self.quit,
        )
        self.indicator.start()

        # Keep running after last window closes
        self.hold()

    def do_activate(self):
        """Called on first launch and when second instance tries to start."""
        pass

    def _on_hotkey(self):
        """Called when global hotkey is pressed (on GTK thread via GLib.idle_add)."""
        if self.window is None:
            self.window = ClipboardWindow(
                db=self.db,
                monitor=self.monitor,
                app=self,
            )
        self.window.toggle()

    def _on_open_settings(self):
        """Open settings dialog from tray menu."""
        if self.window is None:
            self.window = ClipboardWindow(
                db=self.db,
                monitor=self.monitor,
                app=self,
            )
        from .ui.settings_dialog import SettingsDialog
        self.window._settings_open = True
        dialog = SettingsDialog(parent=self.window)
        dialog.connect("close-request", lambda d: setattr(self.window, '_settings_open', False) or False)
        self.window.set_visible(True)
        self.window.present()
        dialog.present()

    def do_shutdown(self):
        if self.indicator:
            self.indicator.stop()
        if self.hotkey_manager:
            self.hotkey_manager.stop()
        if self.monitor:
            self.monitor.stop()
        if self.db:
            self.db.close()
        _remove_pid()
        Adw.Application.do_shutdown(self)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )
    _kill_existing()
    app = ClipboardManagerApp()

    # Handle SIGTERM gracefully for instance replacement
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: app.quit() or True)

    return app.run(sys.argv)
