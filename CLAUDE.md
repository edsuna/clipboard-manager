# Clipboard Manager

## Project Overview
A clipboard manager for Ubuntu 24.04 / GNOME (X11 session) that runs as a background daemon, monitors clipboard changes, stores text and images, and provides a hotkey-activated popup for browsing and pasting clipboard history. Runs entirely in userspace (no sudo).

## Tech Stack
- **Python 3.12** + **GTK4** + **libadwaita** (system PyGObject)
- **python-xlib** (pip) — global hotkey via XGrabKey + XTEST Ctrl+V simulation
- **pynput** (pip) — installed but hotkeys/paste use python-xlib (XRecord-based pynput proved unreliable)
- **xclip** — clipboard read/write (system-installed)
- **Pillow** (pip) — image thumbnail generation
- **SQLite + FTS5** — storage and full-text search

## Environment Constraints
- No sudo access — must use a Python venv with `--system-site-packages` to access system GTK4/PyGObject, plus pip for additional packages
- X11 session (not Wayland)
- `xclip` and `wl-clipboard` are available system-wide
- `wtype`/`xdotool`/`ydotool` are NOT available

## Setup
```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install pynput Pillow python-xlib
```

## Architecture Summary
- **`Adw.Application`** singleton with `com.github.davids.clipman` app ID
- **Clipboard monitoring**: `Gdk.Clipboard.changed` signal (no polling) with fallback to `GLib.timeout_add` polling
- **Global hotkey**: Xlib `XGrabKey` on the root window in a background thread, bridged to GTK main loop via `GLib.idle_add()`
- **Tray indicator**: DBus StatusNotifierItem
- **Storage**: SQLite with FTS5 (text searchable, images as PNG files on disk)
- **UI**: `Adw.Window` popup with `Gtk.SearchEntry` + `Gtk.ListBox` in `Gtk.ScrolledWindow`
- **Paste**: Set clipboard via `xclip`, simulate Ctrl+V via XTEST in a subprocess (clears residual modifiers first)

## Data & Config Locations
- Config: `~/.config/clipboard_manager/config.json`
- Database: `~/.local/share/clipboard_manager/clipboard.db`
- Images: `~/.local/share/clipboard_manager/images/`
- Thumbnails: `~/.local/share/clipboard_manager/thumbs/`

## User Configuration
Settings in `~/.config/clipboard_manager/config.json` (created with defaults on first run):
```json
{
    "hotkey": "<ctrl>+<alt>+d",
    "max_entries": 500
}
```
- `hotkey` — pynput hotkey string (e.g. `"<alt>+d"`, `"<ctrl>+<shift>+v"`)
- `max_entries` — max clipboard entries to retain (oldest non-pinned pruned first)
- Changes require restart

## Key Design Decisions
- **Gtk.ListBox** over Gtk.ListView — simpler API, performant for ≤500 entries
- **Gdk.Clipboard signals** over subprocess polling — no overhead, instant detection
- **Popup near mouse cursor** — positioned with screen bounds checking
- **FTS5 with sync triggers** — INSERT/UPDATE/DELETE triggers keep search index in sync
- **Self-triggered flag** — prevents our own paste operations from being re-captured
- **200ms delay** before Ctrl+V simulation — allows focus to return to previous app
- **Security**: never log clipboard content to stdout/stderr

## Running
```bash
source .venv/bin/activate
python -m clipboard_manager
```

## Status
**Implemented and working.** Core daemon, history popup, search, pinning, paste simulation, tray indicator, and settings dialog are in place.

## License
GPL-3.0-or-later (see LICENSE).
