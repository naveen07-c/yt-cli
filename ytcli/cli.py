"""
ytcli/cli.py
Main CLI entry-point for yt-cli v0.5.0.

Usage:
  yt <query> [flags]        Search and play a video
  yt playlist <url>         Play a YouTube playlist
  yt queue add <query>      Add top result to queue
  yt queue list             Show queued videos
  yt queue play             Play all queued videos
  yt queue clear            Clear the queue
  yt history                Show search history
  yt cache clear            Clear the metadata cache

Flags (usable with yt <query>):
  --audio          Play audio only
  --download       Download video
  --termux         Force Termux TCT mode
  --new-window     Open mpv in a new terminal window
  --no-cache       Skip cache, fetch fresh results
  --version        Show version and exit
"""

import os
import subprocess
import sys

from ytcli import __version__
from ytcli import cache as _cache
from ytcli import queue as _queue
from ytcli.config import load_config
from ytcli.deps import check_dependencies
from ytcli.player import download_video, open_in_browser, play_audio, play_playlist, play_queue, play_video
from ytcli.search import search_youtube
from ytcli.ui import select_video
from ytcli.utils import format_duration, format_views, safe_display_text


HISTORY_FILE = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
    "yt-cli",
    "history",
)

HELP_TEXT = f"""yt-cli v{__version__} — Stream YouTube from your terminal

USAGE
  yt <query>                Search and play a video
  yt <query> --audio        Play audio only
  yt <query> --download     Download the video
  yt <query> --new-window   Open mpv in a new terminal window
  yt <query> --termux       Force Termux TCT (ASCII) mode
  yt <query> --no-cache     Skip cache, fetch fresh results

  yt playlist <url>         Play a full YouTube playlist
  yt queue add <query>      Add top result of a search to the queue
  yt queue list             List the current queue
  yt queue play             Play all queued videos
  yt queue clear            Clear the queue

  yt history                Show past search queries
  yt cache clear            Delete cached search results
  yt --version              Show version

EXAMPLES
  yt "lofi hip hop"
  yt synthwave mix --audio
  yt playlist https://youtube.com/playlist?list=PLxxx
  yt queue add "chill beats"
  yt queue play
"""


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def save_history(query: str) -> None:
    os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(query + "\n")


def show_history() -> None:
    if not os.path.exists(HISTORY_FILE):
        print("  No history yet.")
        return
    with open(HISTORY_FILE, encoding="utf-8") as f:
        print(f.read())


def fzf_menu(options: list, prompt: str) -> str:
    proc = subprocess.Popen(
        ["fzf", "--height=40%", "--layout=reverse", "--border", "--prompt", prompt],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        # Explicit UTF-8 prevents cp1252 crash on Windows for Unicode content
        encoding="utf-8",
        errors="replace",
    )
    stdout, _ = proc.communicate("\n".join(options))
    return stdout.strip()


def choose_action() -> str:
    return fzf_menu(
        ["Play Video", "Play Audio Only", "Download Video", "Open in Browser", "Add to Queue"],
        "Action ❯ ",
    )


def choose_quality(default: str = "720") -> str:
    q = fzf_menu(["1080", "720", "480", "360", "best"], "Quality ❯ ")
    return q if q else default


def choose_speed(default: str = "1") -> str:
    s = fzf_menu(["0.5", "0.75", "1", "1.25", "1.5", "2"], "Speed ❯ ")
    return s if s else default


# ──────────────────────────────────────────────
# Flag parser (no subparsers — plain loop)
# Avoids the argparse issue where the first positional arg is eaten
# by the subparser before free-form query words can be captured.
# ──────────────────────────────────────────────

def _parse_flags(argv: list) -> tuple:
    """
    Split argv into (query_words, flags_dict).
    Known --flags are consumed; everything else becomes query words.
    """
    flags = {
        "audio":      False,
        "download":   False,
        "termux":     False,
        "new_window": False,
        "no_cache":   False,
    }
    query_words = []

    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--audio":
            flags["audio"] = True
        elif tok == "--download":
            flags["download"] = True
        elif tok == "--termux":
            flags["termux"] = True
        elif tok in ("--new-window", "--new_window"):
            flags["new_window"] = True
        elif tok in ("--no-cache", "--no_cache"):
            flags["no_cache"] = True
        elif tok.startswith("--"):
            query_words.append(tok)
        else:
            query_words.append(tok)
        i += 1

    return query_words, flags


# ──────────────────────────────────────────────
# Search + play workflow
# ──────────────────────────────────────────────

def run_search(
    query: str,
    config: dict,
    audio: bool = False,
    download: bool = False,
    new_window: bool = False,
    termux_mode: str = "auto",
    no_cache: bool = False,
) -> None:
    save_history(query)

    print(f"\n  🔍 Searching for '{query}' …")
    videos = search_youtube(
        query,
        limit=config.get("result_limit", 15),
        ttl_minutes=config.get("cache_ttl_minutes", 30),
        no_cache=no_cache,
    )

    if not videos:
        print("  No results found.")
        return

    lines = []
    for idx, v in enumerate(videos):
        title    = safe_display_text(v.get("title", "Unknown"))
        channel  = safe_display_text(v.get("channel", "Unknown"))
        duration = format_duration(v.get("duration"))
        views    = format_views(v.get("view_count"))
        lines.append(f"{title} | {channel} | {duration} | {views} | {idx}")

    selection = select_video(lines, videos)

    if not selection:
        return

    try:
        idx   = int(selection.rsplit("|", 1)[-1].strip())
        video = videos[idx]
    except (ValueError, IndexError):
        print("  Could not determine selected video.")
        return

    video_id = video["id"]
    title    = video.get("title", video_id)

    if audio:
        play_audio(video_id, new_window=new_window, termux_mode=termux_mode)
        return

    if download:
        download_video(video_id)
        return

    action = choose_action()

    if not action:             # BUG-08: user pressed Esc on action menu
        return
    if action == "Play Audio Only":
        play_audio(video_id, new_window=new_window, termux_mode=termux_mode)
        return
    if action == "Download Video":
        download_video(video_id)
        return
    if action == "Open in Browser":
        open_in_browser(video_id)   # BUG-02: works on Android via termux-open-url / am start
        return
    if action == "Add to Queue":
        _queue.add(video_id, title)
        return

    # Default: Play Video
    quality = choose_quality(str(config.get("default_quality", "720")))
    speed   = choose_speed(str(config.get("default_speed", "1")))
    play_video(
        video_id,
        quality=quality,
        speed=speed,
        new_window=new_window,
        termux_mode=termux_mode,
    )


# ──────────────────────────────────────────────
# Main entry-point — manual sys.argv routing
# ──────────────────────────────────────────────

def main() -> None:
    argv = sys.argv[1:]  # drop program name

    # ── No arguments ───────────────────────────
    if not argv or argv in (["--help"], ["-h"]):
        print(HELP_TEXT)
        return

    # ── --version ──────────────────────────────
    if argv == ["--version"]:
        print(f"yt-cli version {__version__}")
        return

    # ── yt history ─────────────────────────────
    if argv == ["history"]:
        show_history()
        return

    # ── yt cache clear ─────────────────────────
    if argv == ["cache", "clear"]:
        n = _cache.clear_all()
        print(f"  ✓ Removed {n} cached result(s).")
        return

    if not check_dependencies():
        return

    config = load_config()

    # ── yt playlist <url> [options] ────────────
    if argv[0] == "playlist" and len(argv) > 1 and argv[1].startswith(("https://youtube.com/", "https://www.youtube.com/", "https://youtu.be/")):
        rest = argv[1:]
        if not rest:
            print("  Usage: yt playlist <youtube-playlist-url>")
            return
        url         = None
        quality     = config.get("default_quality", "1080")
        speed       = config.get("default_speed", "1")
        new_window  = config.get("new_window", False)
        termux_flag = False
        i = 0
        while i < len(rest):
            tok = rest[i]
            if tok == "--quality" and i + 1 < len(rest):
                quality = rest[i + 1]; i += 2; continue
            elif tok == "--speed" and i + 1 < len(rest):
                speed = rest[i + 1]; i += 2; continue
            elif tok in ("--new-window", "--new_window"):
                new_window = True
            elif tok == "--termux":
                termux_flag = True
            elif not tok.startswith("--") and url is None:
                url = tok
            i += 1
        if url is None:
            print("  Usage: yt playlist <url>")
            return
        termux_mode = "tct" if termux_flag else config.get("termux_mode", "auto")
        play_playlist(url, quality=quality, speed=speed,
                      new_window=new_window, termux_mode=termux_mode)
        return

    # ── yt queue <sub> ─────────────────────────
    if argv[0] == "queue" and len(argv) > 1 and argv[1] in {"add", "list", "play", "clear"}:
        sub = argv[1] if len(argv) > 1 else ""

        if sub == "list":
            entries = _queue.list_queue()
            if not entries:
                print("  Queue is empty.")
            else:
                print(f"\n  📋 Queue ({len(entries)} item(s)):\n")
                for i, e in enumerate(entries, 1):
                    print(f"    {i}. {safe_display_text(e.get('title', e.get('id', 'Unknown')))}")
                print()
            return

        if sub == "clear":
            n = _queue.clear()
            print(f"  ✓ Queue cleared ({n} item(s) removed).")
            return

        if sub == "play":
            ids = _queue.all_ids()
            if not ids:
                print("  Queue is empty. Use 'yt queue add <query>' first.")
                return
            rest        = argv[2:]
            quality     = config.get("default_quality", "1080")
            speed       = config.get("default_speed", "1")
            new_window  = config.get("new_window", False)
            termux_flag = False
            i = 0
            while i < len(rest):
                tok = rest[i]
                if tok == "--quality" and i + 1 < len(rest):
                    quality = rest[i + 1]; i += 2; continue
                elif tok == "--speed" and i + 1 < len(rest):
                    speed = rest[i + 1]; i += 2; continue
                elif tok in ("--new-window", "--new_window"):
                    new_window = True
                elif tok == "--termux":
                    termux_flag = True
                i += 1
            termux_mode = "tct" if termux_flag else config.get("termux_mode", "auto")
            completed = play_queue(ids, quality=quality, speed=speed,
                                   new_window=new_window, termux_mode=termux_mode)
            if completed:
                _queue.clear()
                print("  ✓ Queue completed and cleared.")
            return

        if sub == "add":
            q_words = argv[2:]
            if not q_words:
                print("  Usage: yt queue add <search query>")
                return
            query = " ".join(q_words)
            print(f"  🔍 Finding top result for '{query}' …")
            results = search_youtube(query, limit=1, no_cache=False)
            if not results:
                print("  No results found.")
                return
            top = results[0]
            title = top.get("title", top["id"])
            duration = format_duration(top.get("duration"))
            channel  = top.get("channel", "Unknown")
            print(f"  Found: {title}  [{duration}]  — {channel}")
            _queue.add(top["id"], title)
            return

        print("  Usage: yt queue [add|list|play|clear]")
        return

    # ── yt <query> [flags] ── DEFAULT ──────────
    # Everything that doesn't match a known sub-command above is treated
    # as a search query (with optional flags stripped out).
    query_words, flags = _parse_flags(argv)

    if not query_words:
        print(HELP_TEXT)
        return

    query       = " ".join(query_words)
    termux_mode = "tct" if flags["termux"] else config.get("termux_mode", "auto")
    new_window  = flags["new_window"] or config.get("new_window", False)

    run_search(
        query,
        config,
        audio=flags["audio"],
        download=flags["download"],
        new_window=new_window,
        termux_mode=termux_mode,
        no_cache=flags["no_cache"],
    )


if __name__ == "__main__":
    main()
