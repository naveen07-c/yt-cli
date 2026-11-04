"""
ytcli/search.py
Search YouTube via yt-dlp with disk-caching to avoid repeated network round-trips.
"""

import yt_dlp

from ytcli import cache as _cache

RESULT_LIMIT = 30  # Increased to 30 as requested

def search_youtube(query: str, limit: int = RESULT_LIMIT, ttl_minutes: int = 30, no_cache: bool = False):
    """
    Search YouTube for *query* and return a list of video metadata dicts.

    Each dict contains at minimum:
      id, title, channel, duration, view_count, thumbnail

    Results are cached to disk for *ttl_minutes* to avoid redundant
    network calls when the same query is repeated.
    """
    cache_key = f"search::{query}::{limit}"

    if not no_cache:
        cached = _cache.get(cache_key, ttl_minutes=ttl_minutes)
        if cached is not None:
            return cached

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        # Ask yt-dlp to include thumbnail URL in flat extraction
        "write_thumbnail": False,
        "writethumbnail": False,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(
            f"ytsearch{limit}:{query}",
            download=False,
        )

    entries = info.get("entries", [])

    # Normalise: ensure every entry has a 'thumbnail' key
    for entry in entries:
        if not entry.get("thumbnail") and entry.get("id"):
            # YouTube always serves this URL for any video
            entry["thumbnail"] = f"https://i.ytimg.com/vi/{entry['id']}/mqdefault.jpg"

    # A no-cache search bypasses stale data but refreshes the cache with its
    # fresh result for the next invocation.
    _cache.set(cache_key, entries)

    return entries
