"""
ytcli/config.py
Load / create the user config at ~/.config/yt-cli/config.json
"""

import json
import os
import tempfile

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "yt-cli")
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


def _write_config(config: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    fd, path = tempfile.mkstemp(dir=CONFIG_DIR, prefix=".config-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        os.replace(path, CONFIG_FILE)
    except OSError:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def _validated_config(on_disk: object) -> dict:
    """Merge only values with the expected type and supported value."""
    if not isinstance(on_disk, dict):
        return dict(DEFAULT_CONFIG)
    merged = dict(DEFAULT_CONFIG)
    if isinstance(on_disk.get("default_quality"), str):
        merged["default_quality"] = on_disk["default_quality"]
    if isinstance(on_disk.get("default_speed"), str):
        merged["default_speed"] = on_disk["default_speed"]
    if isinstance(on_disk.get("cache_ttl_minutes"), int) and on_disk["cache_ttl_minutes"] > 0:
        merged["cache_ttl_minutes"] = on_disk["cache_ttl_minutes"]
    if on_disk.get("termux_mode") in {"auto", "tct", "x11", "off"}:
        merged["termux_mode"] = on_disk["termux_mode"]
    if isinstance(on_disk.get("new_window"), bool):
        merged["new_window"] = on_disk["new_window"]
    if isinstance(on_disk.get("result_limit"), int) and 1 <= on_disk["result_limit"] <= 100:
        merged["result_limit"] = on_disk["result_limit"]
    return merged


def load_config() -> dict:
    """Load config from disk, creating it with defaults if absent."""
    try:
        if not os.path.exists(CONFIG_FILE):
            _write_config(DEFAULT_CONFIG)
            return dict(DEFAULT_CONFIG)
        with open(CONFIG_FILE, encoding="utf-8") as f:
            on_disk = json.load(f)
        merged = _validated_config(on_disk)
        # Persist merged config so new keys are written
        if merged != on_disk:
            _write_config(merged)
        return merged
    except Exception:
        return dict(DEFAULT_CONFIG)
