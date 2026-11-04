"""
ytcli/queue.py
Persistent video queue for yt-cli.

Queue entries are stored as:
  { "id": "<video_id>", "title": "<title>" }

The queue file lives at ~/.local/share/yt-cli/queue.json
"""

import json
import os
import tempfile
from typing import Optional

_QUEUE_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
    "yt-cli",
)
_QUEUE_FILE = os.path.join(_QUEUE_DIR, "queue.json")


# ──────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────

def _load() -> list:
    """Load queue from disk. Returns list of entry dicts."""
    if not os.path.exists(_QUEUE_FILE):
        return []
    try:
        with open(_QUEUE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _save(entries: list) -> None:
    """Persist *entries* to disk."""
    os.makedirs(_QUEUE_DIR, exist_ok=True)
    try:
        fd, path = tempfile.mkstemp(dir=_QUEUE_DIR, prefix=".queue-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
        os.replace(path, _QUEUE_FILE)
    except OSError as exc:
        print(f"[yt-cli] Warning: could not save queue — {exc}")


# ──────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────

def add(video_id: str, title: str = "") -> None:
    """Append a video to the end of the queue."""
    entries = _load()
    # Avoid duplicates within the same queue session
    if not any(e.get("id") == video_id for e in entries if isinstance(e, dict)):
        entries.append({"id": video_id, "title": title})
        _save(entries)
        print(f"  ✓ Added to queue: {title or video_id}")
    else:
        print(f"  ℹ  Already in queue: {title or video_id}")


def pop() -> Optional[dict]:
    """Remove and return the first item from the queue, or None if empty."""
    entries = _load()
    if not entries:
        return None
    item = entries.pop(0)
    _save(entries)
    return item


def list_queue() -> list:
    """Return a copy of the current queue without modifying it."""
    return _load()


def clear() -> int:
    """Clear the entire queue. Returns number of items removed."""
    entries = _load()
    count = len(entries)
    _save([])
    return count


def all_ids() -> list:
    """Return just the video IDs from the queue (for mpv invocation)."""
    return [e["id"] for e in _load() if isinstance(e, dict) and isinstance(e.get("id"), str)]
