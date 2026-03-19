"""
ytcli/config.py
Load / create the user config at ~/.config/yt-cli/config.json
"""

import json
import os

CONFIG_DIR = os.path.expanduser("~/.config/yt-cli")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_CONFIG = {
    # Playback
    "default_quality": "1080",
    "default_speed": "1",
    # Cache
    "cache_ttl_minutes": 30,
    # Termux  ("auto" | "tct" | "x11" | "off")
    "termux_mode": "auto",
    # Open mpv in a new terminal window (Linux/macOS/Windows only)
    "new_window": False,
    # Number of search results to show
    "result_limit": 30,
}


def load_config() -> dict:
    """Load config from disk, creating it with defaults if absent."""
    if not os.path.exists(CONFIG_DIR):
        os.makedirs(CONFIG_DIR, exist_ok=True)

    if not os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2)
        return dict(DEFAULT_CONFIG)

    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            on_disk = json.load(f)
        # Merge: fill in any keys added in newer versions
        merged = dict(DEFAULT_CONFIG)
        merged.update(on_disk)
        # Persist merged config so new keys are written
        if merged != on_disk:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(merged, f, indent=2)
        return merged
    except Exception:
        return dict(DEFAULT_CONFIG)
