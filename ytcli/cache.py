"""
ytcli/cache.py
Disk-based JSON cache with TTL for search results and metadata.
"""

import hashlib
import json
import os
import tempfile
import time

CACHE_DIR = os.path.join(
    os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
    "yt-cli",
)
MAX_CACHE_FILES = 100


def _cache_path(key: str) -> str:
    """Return the file path for a given cache key."""
    digest = hashlib.sha1(key.encode()).hexdigest()
    return os.path.join(CACHE_DIR, f"{digest}.json")


def get(key: str, ttl_minutes: int = 30):
    """
    Retrieve cached data for *key* if it exists and is not expired.

    Returns the cached Python object on hit, or None on miss/expiry.
    """
    path = _cache_path(key)
    if not os.path.exists(path):
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            envelope = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(envelope, dict):
        return None
    stored_at = envelope.get("stored_at", 0)
    if not isinstance(stored_at, (int, float)) or not isinstance(ttl_minutes, (int, float)):
        return None
    ttl_seconds = ttl_minutes * 60

    if time.time() - stored_at > ttl_seconds:
        # Expired — silently remove and return miss
        try:
            os.remove(path)
        except OSError:
            pass
        return None

    return envelope.get("data")


def set(key: str, data) -> None:
    """Persist *data* to disk under *key*."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = _cache_path(key)
    envelope = {
        "stored_at": time.time(),
        "key": key,
        "data": data,
    }
    try:
        fd, tmp = tempfile.mkstemp(dir=CACHE_DIR, prefix=".cache-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(envelope, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        _prune()
    except OSError:
        pass  # Cache write failure is non-fatal


def _prune() -> None:
    """Keep the newest cache entries and bound on-disk growth."""
    try:
        paths = [os.path.join(CACHE_DIR, name) for name in os.listdir(CACHE_DIR)
                 if name.endswith(".json")]
        paths.sort(key=os.path.getmtime, reverse=True)
        for path in paths[MAX_CACHE_FILES:]:
            os.remove(path)
    except OSError:
        pass


def invalidate(key: str) -> None:
    """Remove cached data for *key* if present."""
    path = _cache_path(key)
    try:
        os.remove(path)
    except OSError:
        pass


def clear_all() -> int:
    """Delete all cache files. Returns number of files removed."""
    removed = 0
    if not os.path.isdir(CACHE_DIR):
        return 0
    for fname in os.listdir(CACHE_DIR):
        if fname.endswith(".json"):
            try:
                os.remove(os.path.join(CACHE_DIR, fname))
                removed += 1
            except OSError:
                pass
    return removed
