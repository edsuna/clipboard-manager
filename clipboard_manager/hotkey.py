"""Global hotkey registration via Xlib XGrabKey.

Uses XGrabKey to grab the key combination on the root window, which
prevents the keystroke from reaching other applications (unlike pynput's
GlobalHotKeys which only monitors via XRecord).
"""

import logging
import threading
from typing import Callable

from gi.repository import GLib
from Xlib import X, XK, display

log = logging.getLogger(__name__)

# Lock-key masks to ignore (NumLock, CapsLock, ScrollLock and combos)
_LOCK_MASKS = [0, X.Mod2Mask, X.LockMask, X.Mod2Mask | X.LockMask]

_MODIFIER_MAP = {
    "ctrl": X.ControlMask,
    "alt": X.Mod1Mask,
    "shift": X.ShiftMask,
    "super": X.Mod4Mask,
    "cmd": X.Mod4Mask,
}


def _parse_hotkey(d, hotkey_str: str):
    """Parse a pynput-style hotkey string into (modifier_mask, keycode).

    E.g. '<ctrl>+<alt>+d' → (ControlMask | Mod1Mask, keycode_for_d)
    """
    parts = hotkey_str.lower().split("+")
    modifiers = 0
    key_name = None
    for part in parts:
        part = part.strip().strip("<>")
        if part in _MODIFIER_MAP:
            modifiers |= _MODIFIER_MAP[part]
        else:
            key_name = part
    if key_name is None:
        raise ValueError(f"No key found in hotkey string: {hotkey_str!r}")

    keysym = XK.string_to_keysym(key_name)
    if keysym == 0:
        raise ValueError(f"Unknown key name: {key_name!r}")
    keycode = d.keysym_to_keycode(keysym)
    if keycode == 0:
        raise ValueError(f"No keycode for keysym: {key_name!r}")
    return modifiers, keycode


class HotkeyManager:
    def __init__(self, hotkey_str: str, callback: Callable):
        self._hotkey_str = hotkey_str
        self._callback = callback
        self._thread = None
        self._display = None
        self._running = False

    def start(self):
        """Start listening for the global hotkey."""
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            self._display = display.Display()
            root = self._display.screen().root
            modifiers, keycode = _parse_hotkey(self._display, self._hotkey_str)

            # Grab for all lock-key combinations
            for extra in _LOCK_MASKS:
                root.grab_key(
                    keycode,
                    modifiers | extra,
                    True,
                    X.GrabModeAsync,
                    X.GrabModeAsync,
                )
            self._display.flush()
            log.info("Hotkey '%s' registered", self._hotkey_str)

            while self._running:
                event = self._display.next_event()
                if event.type == X.KeyPress and event.detail == keycode:
                    GLib.idle_add(self._callback)
        except Exception:
            log.error(
                "Failed to register hotkey '%s'",
                self._hotkey_str,
                exc_info=True,
            )

    def stop(self):
        """Stop the hotkey listener."""
        self._running = False
        if self._display:
            try:
                root = self._display.screen().root
                modifiers, keycode = _parse_hotkey(
                    self._display, self._hotkey_str
                )
                for extra in _LOCK_MASKS:
                    root.ungrab_key(keycode, modifiers | extra)
                self._display.flush()
                self._display.close()
            except Exception:
                pass
            self._display = None
