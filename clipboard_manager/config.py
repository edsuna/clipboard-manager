"""Configuration management for clipboard manager."""

import json
import os
from pathlib import Path


DEFAULTS = {
    "hotkey": "<ctrl>+<alt>+d",
    "max_entries": 500,
}


class Config:
    def __init__(self):
        self.config_dir = Path(os.environ.get(
            "XDG_CONFIG_HOME", Path.home() / ".config"
        )) / "clipboard_manager"
        self.data_dir = Path(os.environ.get(
            "XDG_DATA_HOME", Path.home() / ".local" / "share"
        )) / "clipboard_manager"
        self.images_dir = self.data_dir / "images"
        self.thumbs_dir = self.data_dir / "thumbs"
        self.db_path = self.data_dir / "clipboard.db"
        self.config_path = self.config_dir / "config.json"

        self.hotkey = DEFAULTS["hotkey"]
        self.max_entries = DEFAULTS["max_entries"]

    def ensure_dirs(self):
        """Create all required directories."""
        for d in (self.config_dir, self.data_dir, self.images_dir, self.thumbs_dir):
            d.mkdir(parents=True, exist_ok=True)

    def load(self):
        """Load config from JSON file, creating defaults if needed."""
        self.ensure_dirs()
        if self.config_path.exists():
            try:
                with open(self.config_path) as f:
                    data = json.load(f)
                self.hotkey = data.get("hotkey", DEFAULTS["hotkey"])
                self.max_entries = data.get("max_entries", DEFAULTS["max_entries"])
            except (json.JSONDecodeError, OSError):
                pass
        else:
            self.save()

    def save(self):
        """Write current settings to config file."""
        self.ensure_dirs()
        with open(self.config_path, "w") as f:
            json.dump({
                "hotkey": self.hotkey,
                "max_entries": self.max_entries,
            }, f, indent=4)


config = Config()
