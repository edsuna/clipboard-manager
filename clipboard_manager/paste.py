"""Paste mechanism: set clipboard via xclip, simulate Ctrl+V in a subprocess."""

import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)


def set_clipboard_text(text: str) -> bool:
    """Set clipboard content to text via xclip."""
    try:
        proc = subprocess.run(
            ["xclip", "-selection", "clipboard"],
            input=text.encode("utf-8"),
            timeout=5,
        )
        return proc.returncode == 0
    except Exception:
        log.debug("Failed to set clipboard text", exc_info=True)
        return False


def set_clipboard_image(image_path: str) -> bool:
    """Set clipboard content to an image via xclip."""
    try:
        with open(image_path, "rb") as f:
            proc = subprocess.run(
                ["xclip", "-selection", "clipboard", "-t", "image/png", "-i"],
                stdin=f,
                timeout=5,
            )
        return proc.returncode == 0
    except Exception:
        log.debug("Failed to set clipboard image", exc_info=True)
        return False


# Standalone script run as a subprocess to simulate Ctrl+V.
# Running in a separate process avoids any GTK grab/modal interference.
# Clears all modifier keys first to handle residual state from the
# hotkey combo (Ctrl+Alt+D) that may still be in the X server's key map.
_PASTE_SCRIPT = """\
import time
time.sleep(0.5)
try:
    from Xlib import display as xdisplay, X, XK
    from Xlib.ext import xtest
    d = xdisplay.Display()

    # Release any modifiers that may be stuck from the hotkey combo
    for sym in (XK.XK_Control_L, XK.XK_Control_R,
                XK.XK_Alt_L, XK.XK_Alt_R,
                XK.XK_Shift_L, XK.XK_Shift_R,
                XK.XK_Super_L, XK.XK_Super_R,
                XK.XK_Meta_L, XK.XK_Meta_R):
        kc = d.keysym_to_keycode(sym)
        if kc:
            xtest.fake_input(d, X.KeyRelease, kc)
    d.sync()
    time.sleep(0.05)

    # Now send a clean Ctrl+V
    ctrl = d.keysym_to_keycode(XK.XK_Control_L)
    v = d.keysym_to_keycode(XK.XK_v)
    xtest.fake_input(d, X.KeyPress, ctrl)
    d.sync()
    time.sleep(0.05)
    xtest.fake_input(d, X.KeyPress, v)
    d.sync()
    time.sleep(0.05)
    xtest.fake_input(d, X.KeyRelease, v)
    d.sync()
    time.sleep(0.05)
    xtest.fake_input(d, X.KeyRelease, ctrl)
    d.flush()
    d.close()
except Exception:
    pass
"""


def simulate_paste():
    """Simulate Ctrl+V in a separate subprocess to avoid GTK interference."""
    subprocess.Popen([sys.executable, "-c", _PASTE_SCRIPT])


def paste_entry(entry: dict, monitor=None, **kwargs):
    """Paste a clipboard entry: set clipboard, hide window, simulate Ctrl+V."""
    if monitor:
        monitor.set_ignore_next()

    if entry["content_type"] == "text":
        set_clipboard_text(entry["text_content"])
    elif entry["content_type"] == "image" and entry.get("image_path"):
        if Path(entry["image_path"]).exists():
            set_clipboard_image(entry["image_path"])
        else:
            log.debug("Image file missing: %s", entry["image_path"])
            return

    simulate_paste()
