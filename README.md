# Clipboard Manager

A clipboard history manager for Ubuntu / GNOME on X11. Runs as a background
daemon, monitors clipboard changes, stores text and images, and provides a
hotkey-activated popup for browsing, searching, and pasting clipboard history.
Runs entirely in userspace — no sudo required.

## Features

- **Clipboard history** — captures text and images automatically (event-driven
  via GTK clipboard signals, no polling)
- **Global hotkey** — press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>D</kbd>
  (configurable) to open the history popup near the mouse cursor
- **Full-text search** — instant search over text history (SQLite FTS5)
- **Pinning** — pin entries to keep them from being pruned
- **One-keystroke paste** — selecting an entry sets the clipboard and
  simulates Ctrl+V into the previously focused window
- **System tray indicator** — StatusNotifierItem tray icon with menu
- **Image support** — images stored as PNG with generated thumbnails

## Requirements

- Ubuntu 24.04 (or similar) with GNOME on an **X11 session** (not Wayland)
- Python 3.12+
- System packages (preinstalled on stock Ubuntu GNOME):
  - GTK4 + libadwaita + PyGObject (`python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`)
  - `xclip`

## Installation

```bash
git clone https://github.com/edsuna/clipboard-manager.git
cd clipboard-manager

# Create a venv that can see the system GTK4/PyGObject bindings
python3 -m venv --system-site-packages .venv
source .venv/bin/activate

# Install pip dependencies
pip install pynput Pillow python-xlib
```

## Running

```bash
source .venv/bin/activate
python -m clipboard_manager
```

Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>D</kbd> to open the clipboard
history popup. Type to search, <kbd>Enter</kbd> or click to paste,
<kbd>Esc</kbd> to dismiss.

### Autostart on login

A desktop entry template is provided in `data/com.github.davids.clipman.desktop`.
Edit the `Exec=` and `Path=` lines to point at your clone location, then:

```bash
cp data/com.github.davids.clipman.desktop ~/.config/autostart/
```

## Configuration

Settings live in `~/.config/clipboard_manager/config.json` (created with
defaults on first run), and can also be changed from the in-app settings
dialog:

```json
{
    "hotkey": "<ctrl>+<alt>+d",
    "max_entries": 500
}
```

| Key | Description |
| --- | --- |
| `hotkey` | Hotkey string, e.g. `"<ctrl>+<alt>+d"`, `"<ctrl>+<shift>+v"` (modifiers: `ctrl`, `alt`, `shift`, `super`) |
| `max_entries` | Maximum entries to retain; oldest non-pinned entries are pruned first |

Changes to the config file require a restart.

## Data locations

| Path | Contents |
| --- | --- |
| `~/.config/clipboard_manager/config.json` | Settings |
| `~/.local/share/clipboard_manager/clipboard.db` | SQLite database (FTS5-indexed) |
| `~/.local/share/clipboard_manager/images/` | Full-size clipboard images (PNG) |
| `~/.local/share/clipboard_manager/thumbs/` | Image thumbnails |

## How it works

- **`Adw.Application`** singleton (`com.github.davids.clipman`) with a
  GTK4/libadwaita popup window
- **Clipboard monitoring** via the `Gdk.Clipboard.changed` signal, with a
  polling fallback
- **Global hotkey** registered with Xlib `XGrabKey` on the X root window
  (python-xlib), bridged to the GTK main loop with `GLib.idle_add()`
- **Paste simulation** via XTEST in a separate subprocess, clearing residual
  modifier state from the hotkey combo before sending Ctrl+V
- **Storage** in SQLite with FTS5 sync triggers keeping the search index
  consistent
- **Privacy**: clipboard content is never logged to stdout/stderr

## License

This project is licensed under the GNU General Public License v3.0 or later —
see the [LICENSE](LICENSE) file for details.
