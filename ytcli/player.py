"""
ytcli/player.py — Cross-platform mpv launcher
==============================================

FINAL BUG FIX NOTES
───────────────────
AUDIO DISAPPEARED AT 1080p
  Root cause: we were passing two separate stream URLs (video + audio) to
  mpv-android via --es audio_url Intent extra. mpv-android's MPVActivity
  does NOT read that extra — it only reads the -d data URI. So it played
  video with no audio.

  Fix: ALWAYS use "best[ext=mp4]" format which picks the highest-quality
  SINGLE pre-muxed progressive stream (video+audio in one URL). YouTube
  serves these up to 1080p for virtually all videos. We never split into
  bestvideo+bestaudio for the Android path.

VOLUME BUTTONS NOT WORKING IN AUDIO-ONLY
  Root cause: mpv on Termux with --ao=opensles requests AudioFocus but
  does NOT register an Android MediaSession. Without a MediaSession,
  Android routes hardware volume keys to the ringer, not to mpv.

  Fix: --input-media-keys=yes makes mpv register a proper MediaSession
  with Android via the opensles backend. This routes volume keys, shows
  media controls in the notification shade, and properly holds AudioFocus.

TERMUX MPV CANNOT USE --ytdl-format
  Termux's mpv binary is not compiled with the yt-dlp/ytdl hook. Passing
  --ytdl-format silently fails — mpv tries to open youtube.com/watch as
  a raw URL and gets nothing. Fix: always use yt-dlp to extract the direct
  stream URL first, then pass that to mpv.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import shlex
import subprocess
import sys
from urllib.parse import urlparse


# ──────────────────────────────────────────────
# Environment helpers
# ──────────────────────────────────────────────

def _is_termux() -> bool:
    prefix = os.environ.get("PREFIX", "")
    return "com.termux" in prefix or "/data/data/com.termux" in prefix


def _has_termux_x11() -> bool:
    return shutil.which("termux-x11") is not None


def _system() -> str:
    if _is_termux():
        return "Termux"
    return platform.system()


def _mpv_binary() -> str:
    prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
    t = os.path.join(prefix, "bin", "mpv")
    if os.path.isfile(t):
        return t
    return shutil.which("mpv") or "mpv"


def _ytdlp_cmd() -> list[str]:
    """Run yt-dlp from this application's Python environment.

    This works when ytplay-cli is installed with pipx, where dependency
    executables are deliberately not exposed on the user's PATH.
    """
    return [sys.executable, "-m", "yt_dlp"]


def _has_am() -> bool:
    return shutil.which("am") is not None


def _is_youtube_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname in {
        "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    }


def _youtube_watch_url(video_id: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        print("[yt-cli] Refusing an invalid YouTube video ID.")
        return None
    return f"https://youtube.com/watch?v={video_id}"


# ──────────────────────────────────────────────
# mpv APK detection (Android 11+ Package Visibility aware)
# ──────────────────────────────────────────────

_MPV_APK_CANDIDATES = [
    ("is.xyz.mpv",              "is.xyz.mpv/.MPVActivity"),
    ("live.mehiz.mpvkt",        "live.mehiz.mpvkt/.presentation.MainActivity"),
    ("com.devxiny.mpv.android", "com.devxiny.mpv.android/.MainActivity"),
]


def _detect_mpv_apk():
    """
    Return (pkg, component) for the first detected mpv APK.
    Tries pm -U 0 first (bypasses Android 11+ Package Visibility),
    then plain pm, then falls back to first candidate so am start
    can try anyway and give a clear error if not installed.
    """
    if not shutil.which("pm"):
        return _MPV_APK_CANDIDATES[0]

    for pm_args in [["pm", "list", "packages", "-U", "0"],
                    ["pm", "list", "packages"]]:
        try:
            res = subprocess.run(pm_args, capture_output=True, text=True, timeout=8)
            for pkg, component in _MPV_APK_CANDIDATES:
                if pkg in res.stdout:
                    return (pkg, component)
        except Exception:
            continue

    return _MPV_APK_CANDIDATES[0]  # blind attempt


# ──────────────────────────────────────────────
# yt-dlp URL extraction helpers
# ──────────────────────────────────────────────

def _ytdlp_get_url(youtube_url: str, fmt: str, label: str) -> str | None:
    """
    Run yt-dlp --get-url with the given format string.
    Returns the first HTTP URL from stdout, or None on failure.
    """
    try:
        res = subprocess.run(
            _ytdlp_cmd() + ["--get-url", "-f", fmt,
             "--no-playlist", youtube_url],
            capture_output=True, text=True, timeout=40,
        )
        urls = [l.strip() for l in res.stdout.splitlines()
                if l.strip().startswith("http")]
        if urls:
            print(f"  ✓ {label} stream ready.")
            return urls[0]
        if res.stderr.strip():
            print(f"  [!] yt-dlp: {res.stderr.strip()[:150]}")
        return None
    except subprocess.TimeoutExpired:
        print("  [!] yt-dlp timed out.")
        return None
    except Exception as e:
        print(f"  [!] yt-dlp error: {e}")
        return None


def _extract_video_stream(youtube_url: str, quality: str = "720") -> str | None:
    """
    Extract a single pre-muxed (video+audio) stream URL for mpv-android.

    KEY DESIGN: We ALWAYS use "best[ext=mp4]" style formats that return
    ONE URL containing both video and audio. We never use bestvideo+bestaudio
    which returns two separate URLs that mpv-android cannot handle via Intent.

    YouTube progressive streams:
      - Up to 1080p for most videos as mp4
      - Up to 720p guaranteed for all videos
      - These are single files with both V+A muxed in

    Quality is respected — we ask for the best stream at or below the
    requested quality. If the user picks 1080p but only 720p is available
    as a merged stream, yt-dlp returns the best it can find.
    """
    print(f"  ⏳ Extracting video stream ({quality}p) …")

    if quality == "best":
        fmt = "best[ext=mp4]/best[ext=webm]/best"
    else:
        fmt = (
            f"best[height<={quality}][ext=mp4]"
            f"/best[height<={quality}][ext=webm]"
            f"/best[height<={quality}]"
            f"/best[ext=mp4]/best"
        )

    return _ytdlp_get_url(youtube_url, fmt, f"video ({quality}p)")


def _extract_audio_stream(youtube_url: str) -> str | None:
    """
    Extract a direct audio stream URL.
    Prefer m4a/aac (Android-native hardware decoders).
    Falls back to any audio stream.
    """
    print("  ⏳ Extracting audio stream …")
    fmt = "bestaudio[ext=m4a]/bestaudio[ext=aac]/bestaudio/best[ext=m4a]/best"
    return _ytdlp_get_url(youtube_url, fmt, "audio")


# ──────────────────────────────────────────────
# mpv-android APK launcher
# ──────────────────────────────────────────────

def _launch_in_mpv_apk(stream_url: str) -> bool:
    """
    Open a single direct media URL in the installed mpv APK via am start.
    stream_url must be a pre-muxed URL (video+audio in one file).
    """
    if not _has_am():
        print("  [!] 'am' not in PATH.")
        return False

    pkg, component = _detect_mpv_apk()
    print(f"  ▶  Opening in {pkg} …")

    try:
        result = subprocess.run(
            ["am", "start", "--user", "0",
             "-a", "android.intent.action.VIEW",
             "-d", stream_url,
             "-n", component],
            capture_output=True, text=True, timeout=10,
        )
        out = (result.stdout + result.stderr).strip()
        if result.returncode == 0 and "error" not in out.lower():
            print(f"  ✓ {pkg} launched!\n")
            return True
        if "Starting:" in out:
            print(f"  ✓ {pkg} launched!\n")
            return True
        print(f"  [!] am start failed: {out[:200]}")
        return False
    except Exception as e:
        print(f"  [!] am start exception: {e}")
        return False


# ──────────────────────────────────────────────
# Termux audio-only (volume-button aware)
# ──────────────────────────────────────────────

def _termux_audio_only(youtube_url: str) -> None:
    """
    Play audio via Termux mpv.

    Two fixes combined:

    1. Extract stream URL with yt-dlp first — Termux mpv is NOT built
       with the ytdl hook so --ytdl-format is silently ignored and
       youtube.com/watch URLs play nothing.

    2. --input-media-keys=yes — registers an Android MediaSession so
       hardware volume buttons route to mpv instead of the ringer.
       Without this flag, Android doesn't know mpv is playing audio and
       sends volume events to the last app that had a visible media session.
    """
    audio_url = _extract_audio_stream(youtube_url)
    if not audio_url:
        print("  [!] Could not extract audio stream. Aborting.")
        return

    mpv = _mpv_binary()
    print("  ▶  Playing audio  (volume buttons now control playback) …\n")

    subprocess.run([
        mpv,
        "--vo=null",               # no video output
        "--audio-display=no",      # audio-only session
        "--ao=opensles",           # Android AudioFocus via OpenSL ES
        "--input-media-keys=yes",  # ← registers MediaSession → volume keys work
        "--save-position-on-quit=yes",
        "--cache=yes",
        "--demuxer-max-bytes=20M",
        "--network-timeout=15",
        audio_url,                 # direct stream URL, not youtube.com/watch
    ])


# ──────────────────────────────────────────────
# Termux-X11 video
# ──────────────────────────────────────────────

def _play_termux_x11(youtube_url: str, quality: str = "720") -> None:
    """
    Play video via Termux-X11.
    Must use --gpu-context=x11egl explicitly — mpv's auto-probe skips it
    and fails with 'Failed initializing any suitable GPU context'.
    Fallback: --vo=x11 software renderer (always works, slower).
    """
    os.environ.setdefault("DISPLAY", ":0")
    mpv = _mpv_binary()

    # X11 path still needs stream extraction (Termux mpv has no ytdl hook)
    video_url = _extract_video_stream(youtube_url, quality)
    if not video_url:
        print("  [!] Could not extract stream. Falling back to audio-only.")
        _termux_audio_only(youtube_url)
        return

    base = [
        "--ao=opensles",
        "--input-media-keys=yes",
        "--save-position-on-quit=yes",
        "--cache=yes",
        "--demuxer-max-bytes=50M",
        "--network-timeout=15",
        "--hwdec=no",
    ]

    print("\n  ▶  Trying Termux-X11 (gpu/x11egl) …")
    r = subprocess.run([mpv] + base + ["--vo=gpu", "--gpu-context=x11egl",
                                        "--gpu-api=opengl", video_url])
    if r.returncode == 0:
        return

    print("\n  [!] x11egl failed. Trying --vo=x11 (software) …")
    subprocess.run([mpv] + base + ["--vo=x11", video_url])


# ──────────────────────────────────────────────
# Main Termux dispatcher
# ──────────────────────────────────────────────

def _play_on_termux(
    youtube_url: str,
    quality: str = "720",
    audio_only: bool = False,
    termux_mode: str = "auto",
) -> None:
    """
    Priority order:
      1. yt-dlp extract single merged stream → mpv-android APK  (full video+audio)
      2. Termux-X11 with x11egl → software fallback             (X11 video)
      3. Audio-only via opensles + MediaSession                  (always works)
    """
    if audio_only or termux_mode == "tct":
        _termux_audio_only(youtube_url)
        return

    # ── Priority 1: mpv-android APK ──
    if _has_am():
        stream_url = _extract_video_stream(youtube_url, quality)
        if stream_url:
            ok = _launch_in_mpv_apk(stream_url)
            if ok:
                return
        print("  [!] mpv APK path failed. Trying next option …")
    else:
        print("  [!] 'am' unavailable.")

    # ── Priority 2: Termux-X11 ──
    if termux_mode != "tct" and _has_termux_x11():
        _play_termux_x11(youtube_url, quality=quality)
        return

    # ── Priority 3: audio-only ──
    print("\n  [!] No video output available. Falling back to audio-only.\n")
    _termux_audio_only(youtube_url)


# ──────────────────────────────────────────────
# Desktop helpers
# ──────────────────────────────────────────────

def _common_flags(quality: str = "1080", speed: str = "1") -> list:
    if quality == "best":
        fmt = "bestvideo+bestaudio/best"
    else:
        fmt = f"bestvideo[height<={quality}]+bestaudio/bestvideo+bestaudio/best"
    return [
        f"--ytdl-format={fmt}",
        f"--speed={speed}",
        "--save-position-on-quit=yes",
        "--cache=yes",
        "--demuxer-max-bytes=50M",
        "--demuxer-readahead-secs=30",
        "--hr-seek=yes",
        "--keep-open=no",
    ]


def _spawn_in_new_window(cmd: list) -> None:
    sys_name = _system()
    if sys_name == "Windows":
        if shutil.which("wt"):
            subprocess.Popen(["wt", "new-tab", "--"] + cmd)
        else:
            subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return
    if sys_name == "Darwin":
        shell_cmd = shlex.join(cmd)
        apple_script_cmd = shell_cmd.replace("\\", "\\\\").replace('"', '\\"')
        script = 'tell application "Terminal" to do script "{}"'.format(apple_script_cmd)
        subprocess.Popen(["osascript", "-e", script])
        return
    if sys_name == "Linux":
        for term in ["gnome-terminal", "xfce4-terminal", "konsole", "xterm", "alacritty"]:
            if shutil.which(term):
                sep = "--" if term in ("gnome-terminal", "xfce4-terminal") else "-e"
                subprocess.Popen([term, sep] + cmd)
                return
    subprocess.run(cmd)


# ──────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────

def play_video(
    video_id: str,
    quality: str = "720",
    speed: str = "1",
    new_window: bool = False,
    termux_mode: str = "auto",
) -> None:
    url = f"https://youtube.com/watch?v={video_id}"
    sys_name = _system()
    if sys_name == "Termux":
        _play_on_termux(url, quality=quality, termux_mode=termux_mode)
        return
    mpv = _mpv_binary()
    flags = _common_flags(quality, speed)
    cmd = [mpv] + flags + [url]
    _spawn_in_new_window(cmd) if new_window else subprocess.run(cmd)


def play_audio(
    video_id: str,
    new_window: bool = False,
    termux_mode: str = "auto",
) -> None:
    url = f"https://youtube.com/watch?v={video_id}"
    sys_name = _system()
    if sys_name == "Termux":
        _termux_audio_only(url)
        return
    mpv = _mpv_binary()
    flags = [
        "--ytdl-format=bestaudio/best", "--no-video",
        "--save-position-on-quit=yes", "--cache=yes", "--demuxer-max-bytes=20M",
    ]
    cmd = [mpv] + flags + [url]
    _spawn_in_new_window(cmd) if new_window else subprocess.run(cmd)


def play_playlist(
    playlist_url: str,
    quality: str = "720",
    speed: str = "1",
    new_window: bool = False,
    termux_mode: str = "auto",
) -> None:
    if not _is_youtube_url(playlist_url):
        print("[yt-cli] Playlist URL must be an HTTPS YouTube URL.")
        return
    sys_name = _system()
    if sys_name == "Termux":
        try:
            result = subprocess.run(
                _ytdlp_cmd() + ["--flat-playlist", "--print", "id", playlist_url],
                capture_output=True, text=True, timeout=40,
            )
            video_ids = [line.strip() for line in result.stdout.splitlines()
                         if re.fullmatch(r"[A-Za-z0-9_-]{11}", line.strip())]
        except (OSError, subprocess.TimeoutExpired):
            video_ids = []
        if not video_ids:
            print("[yt-cli] Could not read any videos from that playlist.")
            return
        for index, video_id in enumerate(video_ids, 1):
            print(f"\n  ── Playlist item {index}/{len(video_ids)} ──")
            _play_on_termux(f"https://youtube.com/watch?v={video_id}", quality=quality,
                            termux_mode=termux_mode)
        return
    mpv = _mpv_binary()
    flags = [f for f in _common_flags(quality, speed) if not f.startswith("--keep-open")]
    cmd = [mpv] + flags + [playlist_url]
    _spawn_in_new_window(cmd) if new_window else subprocess.run(cmd)


def play_queue(
    video_ids: list,
    quality: str = "720",
    speed: str = "1",
    new_window: bool = False,
    termux_mode: str = "auto",
) -> bool:
    if not video_ids:
        print("[yt-cli] Queue is empty.")
        return False
    sys_name = _system()
    if sys_name == "Termux":
        total = len(video_ids)
        for i, vid in enumerate(video_ids, 1):
            url = f"https://youtube.com/watch?v={vid}"
            print(f"\n  ── Track {i}/{total} ──")
            _play_on_termux(url, quality=quality, termux_mode=termux_mode)
            if i < total:
                try:
                    input("\n  Press Enter for next track (Ctrl-C to stop) …")
                except (KeyboardInterrupt, EOFError):
                    print("\n  Queue stopped.")
                    return False
        return True
    urls = [f"https://youtube.com/watch?v={v}" for v in video_ids]
    mpv = _mpv_binary()
    flags = [f for f in _common_flags(quality, speed) if not f.startswith("--keep-open")]
    cmd = [mpv] + flags + urls
    if new_window:
        _spawn_in_new_window(cmd)
        return True
    return subprocess.run(cmd).returncode == 0


def download_video(video_id: str) -> None:
    url = f"https://youtube.com/watch?v={video_id}"
    if shutil.which("ffmpeg") is None:
        print("[yt-cli] ffmpeg is required to merge video and audio downloads.")
        return
    subprocess.run(_ytdlp_cmd() + [
        "--format", "bestvideo+bestaudio/best",
        "--merge-output-format", "mp4",
        "--no-playlist",
        url,
    ])


def open_in_browser(video_id: str) -> None:
    """Open a YouTube video in the system browser (Android-aware)."""
    url = f"https://youtube.com/watch?v={video_id}"
    sys_name = _system()

    if sys_name != "Termux":
        import webbrowser
        webbrowser.open(url)
        return

    # termux-open-url is the cleanest method on Android
    if shutil.which("termux-open-url"):
        r = subprocess.run(["termux-open-url", url],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            print(f"  ✓ Opened: {url}")
            return

    # Fallback: Android browser intent
    if _has_am():
        r = subprocess.run(
            ["am", "start", "--user", "0",
             "-a", "android.intent.action.VIEW",
             "-d", url, "-t", "text/html"],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode == 0 or "Starting:" in (r.stdout + r.stderr):
            print(f"  ✓ Opened: {url}")
            return

    if shutil.which("xdg-open"):
        subprocess.run(["xdg-open", url])
        return

    print(f"  [!] Cannot open browser. URL: {url}")
