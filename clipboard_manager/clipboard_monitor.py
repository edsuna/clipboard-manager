"""Clipboard monitoring via Gdk.Clipboard signals."""

import logging
import time
import uuid
from pathlib import Path

import gi
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from .config import config
from .db import ClipboardDB, content_hash

log = logging.getLogger(__name__)


class ClipboardMonitor:
    def __init__(self, db: ClipboardDB):
        self.db = db
        self._ignore_until = 0.0
        self._last_hash = None
        self._clipboard = None
        self._poll_id = None

    def start(self):
        """Start monitoring clipboard changes."""
        display = Gdk.Display.get_default()
        if display is None:
            log.error("No display available")
            return
        self._clipboard = display.get_clipboard()
        self._clipboard.connect("changed", self._on_clipboard_changed)
        log.info("Clipboard monitor started (signal mode)")

    def stop(self):
        """Stop monitoring."""
        if self._poll_id:
            GLib.source_remove(self._poll_id)
            self._poll_id = None

    def set_ignore_next(self):
        """Ignore all clipboard changes for the next 2 seconds.

        The Gdk.Clipboard 'changed' signal can fire multiple times for a
        single xclip write. A boolean flag only catches the first, leaving
        subsequent signals to trigger a read_text_async that can interfere
        with xclip's selection ownership before the paste subprocess fires.
        """
        self._ignore_until = time.monotonic() + 2.0

    def _on_clipboard_changed(self, clipboard):
        """Handle clipboard content change signal."""
        if time.monotonic() < self._ignore_until:
            return
        # Small delay to let clipboard content settle
        GLib.timeout_add(50, self._read_clipboard)

    def _read_clipboard(self):
        """Read current clipboard content."""
        formats = self._clipboard.get_formats()
        # Check for image first (more specific), then text
        if formats.contain_mime_type("image/png") or formats.contain_mime_type("image/jpeg"):
            self._clipboard.read_texture_async(None, self._on_texture_read)
        elif formats.contain_gtype(str):
            self._clipboard.read_text_async(None, self._on_text_read)
        return GLib.SOURCE_REMOVE

    def _on_text_read(self, clipboard, result):
        """Callback when text content is read."""
        try:
            text = clipboard.read_text_finish(result)
        except Exception:
            return
        if not text:
            return
        h = content_hash(text.encode("utf-8"))
        if h == self._last_hash:
            return
        self._last_hash = h
        self.db.add_text(text)

    def _on_texture_read(self, clipboard, result):
        """Callback when image content is read."""
        try:
            texture = clipboard.read_texture_finish(result)
        except Exception:
            return
        if texture is None:
            return
        # Save texture as PNG
        png_bytes = texture.save_to_png_bytes()
        data = png_bytes.get_data()
        if not data:
            return
        h = content_hash(data)
        if h == self._last_hash:
            return
        self._last_hash = h
        filename = f"{uuid.uuid4().hex}.png"
        image_path = config.images_dir / filename
        with open(image_path, "wb") as f:
            f.write(data)
        # Generate thumbnail
        self._make_thumbnail(image_path)
        self.db.add_image(str(image_path), data)

    def _make_thumbnail(self, image_path: Path):
        """Generate a 48x48 thumbnail."""
        try:
            from PIL import Image
            img = Image.open(image_path)
            img.thumbnail((48, 48))
            thumb_path = config.thumbs_dir / image_path.name
            img.save(str(thumb_path), "PNG")
        except Exception:
            log.debug("Failed to create thumbnail", exc_info=True)
