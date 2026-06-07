"""Custom row widget for clipboard entries."""

import time
from datetime import datetime
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GdkPixbuf, Pango

from ..config import config


def _relative_time(timestamp_str: str) -> str:
    """Convert a timestamp string to a relative time like '2 min ago'."""
    try:
        dt = datetime.fromisoformat(timestamp_str)
        delta = time.time() - dt.timestamp()
    except (ValueError, TypeError):
        return ""
    if delta < 60:
        return "just now"
    elif delta < 3600:
        m = int(delta / 60)
        return f"{m} min ago"
    elif delta < 86400:
        h = int(delta / 3600)
        return f"{h}h ago"
    else:
        d = int(delta / 86400)
        return f"{d}d ago"


def create_entry_row(entry: dict) -> Gtk.Box:
    """Create a row widget for a clipboard entry."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    row.set_margin_top(4)
    row.set_margin_bottom(4)
    row.set_margin_start(8)
    row.set_margin_end(8)

    # Type icon
    if entry["content_type"] == "text":
        icon = Gtk.Image.new_from_icon_name("edit-copy-symbolic")
    else:
        icon = Gtk.Image.new_from_icon_name("image-x-generic-symbolic")
    icon.set_pixel_size(16)
    icon.add_css_class("dim-label")
    row.append(icon)

    # Content area (text preview or image thumbnail)
    content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    content_box.set_hexpand(True)

    if entry["content_type"] == "text":
        preview = entry.get("preview") or ""
        if len(preview) > 100:
            preview = preview[:100] + "..."
        label = Gtk.Label(label=preview)
        label.set_xalign(0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(60)
        label.set_single_line_mode(True)
        content_box.append(label)
    else:
        thumb_path = None
        if entry.get("image_path"):
            thumb_path = config.thumbs_dir / Path(entry["image_path"]).name
        if thumb_path and thumb_path.exists():
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    str(thumb_path), 48, 48, True
                )
                image = Gtk.Picture.new_for_pixbuf(pixbuf)
                image.set_size_request(48, 48)
                content_box.append(image)
            except Exception:
                label = Gtk.Label(label="[image]")
                label.set_xalign(0)
                content_box.append(label)
        else:
            label = Gtk.Label(label="[image]")
            label.set_xalign(0)
            content_box.append(label)

    row.append(content_box)

    # Timestamp
    time_label = Gtk.Label(label=_relative_time(entry.get("created_at", "")))
    time_label.add_css_class("dim-label")
    time_label.add_css_class("caption")
    row.append(time_label)

    # Pin indicator
    if entry.get("pinned"):
        pin_icon = Gtk.Image.new_from_icon_name("view-pin-symbolic")
        pin_icon.set_pixel_size(12)
        pin_icon.add_css_class("dim-label")
        row.append(pin_icon)

    return row
