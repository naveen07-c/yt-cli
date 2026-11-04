"""
ytcli/ui.py
fzf-based video selector.

Preview strategy (cross-platform, no jq required):
  - All metadata is dumped to a temp JSON file at launch.
  - A tiny Python script reads that file and prints the preview.
  - fzf calls: python <preview_script.py> {-1} (where {-1} is the safe index field)
  - Zero network calls, full Unicode support, works on Windows/macOS/Linux/Termux.

Thumbnail rendering (optional):
  - chafa, timg, or kitty icat — auto-detected.
  - Skipped silently if none are available.
"""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile


# ──────────────────────────────────────────────
# Thumbnail renderer detection
# ──────────────────────────────────────────────

def _thumbnail_renderer():
    """Return 'chafa', 'timg', 'kitty', or None."""
    term = os.environ.get("TERM", "") + os.environ.get("TERM_PROGRAM", "")
    if "kitty" in term.lower() and shutil.which("kitty"):
        return "kitty"
    if shutil.which("chafa"):
        return "chafa"
    if shutil.which("timg"):
        return "timg"
    return None


# ──────────────────────────────────────────────
# Python preview script (replaces jq + bash)
# ──────────────────────────────────────────────

def _build_python_preview(meta_file: str, renderer) -> str:
    """
    Return the source of a self-contained Python preview script.

    fzf calls it as:  python <script> <selected_line>
    The script parses the index from the line, reads the metadata JSON,
    and prints a formatted card (with optional thumbnail).
    """
    # Escape backslashes for embedding in a Python string literal
    safe_meta = meta_file.replace("\\", "\\\\")

    thumb_code = ""
    if renderer == "chafa":
        thumb_code = r"""
try:
    thumb_path = _download_thumbnail(thumb)
    if thumb_path:
        subprocess.run(["chafa", "--size=40x12", thumb_path],
                       stderr=subprocess.DEVNULL)
        os.remove(thumb_path)
except Exception:
    pass
"""
    elif renderer == "timg":
        thumb_code = r"""
try:
    if thumb:
        subprocess.run(["timg", "--size=40x12", thumb],
                       stderr=subprocess.DEVNULL)
except Exception:
    pass
"""
    elif renderer == "kitty":
        thumb_code = r"""
try:
    thumb_path = _download_thumbnail(thumb)
    if thumb_path:
        subprocess.run(
            ["kitty", "+kitten", "icat", "--align", "left",
             "--scale-up", "--place", "40x12@0x0", thumb_path],
            stderr=subprocess.DEVNULL)
        os.remove(thumb_path)
except Exception:
    pass
"""

    script = f'''# -*- coding: utf-8 -*-
"""yt-cli fzf preview script — auto-generated, do not edit."""
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

# Force UTF-8 output to prevent cp1252 crash on Windows when printing emojis/unicode
if sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def _display_text(value):
    return "".join(ch for ch in str(value or "") if ch >= " " and ch not in "\x7f\x1b")

# ── Read the selected line (fzf passes it as first argument) ──────────────────
line = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""

# ── Extract 0-based index (last pipe-separated field) ─────────────────────────
try:
    idx = int(line.rsplit("|", 1)[-1].strip())
except (ValueError, IndexError):
    print("Press Enter to preview.")
    sys.exit(0)

# ── Load metadata from the temp file written by search.py ─────────────────────
meta_file = "{safe_meta}"
try:
    with open(meta_file, encoding="utf-8") as f:
        videos = json.load(f)
    v = videos[idx]
except Exception as exc:
    print(f"Preview error: {{exc}}")
    sys.exit(0)

title   = _display_text(v.get("title", "Unknown"))
channel = _display_text(v.get("channel", "Unknown"))

views   = v.get("view_count", 0) or 0
dur     = v.get("duration",   0) or 0
def _safe_thumbnail_url(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "https" and parsed.hostname == "i.ytimg.com":
        return url
    return ""

thumb   = _safe_thumbnail_url(v.get("thumbnail", ""))
vid     = v.get("id",         "")

def _download_thumbnail(url):
    """Download a small, trusted thumbnail to an exclusive temporary file."""
    if not _safe_thumbnail_url(url):
        return None
    fd, path = tempfile.mkstemp(prefix="yt-cli-thumb-", suffix=".jpg")
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            data = response.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise ValueError("thumbnail exceeds size limit")
        with os.fdopen(fd, "wb") as image:
            image.write(data)
        return path
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(path)
        except OSError:
            pass
        return None

# ── Format date (try timestamp first, then upload_date) ───────────────────────
ts = v.get("timestamp") or v.get("release_timestamp")
date_str = v.get("upload_date", "")

if ts:
    date_fmt = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
elif len(date_str) == 8:
    date_fmt = f"{{date_str[:4]}}-{{date_str[4:6]}}-{{date_str[6:]}}"
else:
    date_fmt = date_str or "Unknown"

# ── Format duration ───────────────────────────────────────────────────────────
h, rem = divmod(int(dur), 3600)
m, s   = divmod(rem, 60)
duration_fmt = f"{{h}}:{{m:02d}}:{{s:02d}}" if h else f"{{m}}:{{s:02d}}"

# ── Format views ──────────────────────────────────────────────────────────────
if views >= 1_000_000:
    views_fmt = f"{{views/1_000_000:.1f}}M"
elif views >= 1_000:
    views_fmt = f"{{views/1_000:.1f}}K"
else:
    views_fmt = str(views)

# ── Optional thumbnail ────────────────────────────────────────────────────────
{thumb_code}

# ── Print preview card ────────────────────────────────────────────────────────
sep = "\\u2501" * 42
print(sep)
print(f" \\U0001f4fa  {{title}}")
print(sep)
print()
print(f" \\U0001f3d9  Channel  : {{channel}}")
print(f" \\U0001f441  Views    : {{views_fmt}}")
print(f" \\u23f1  Duration : {{duration_fmt}}")
if date_fmt != "Unknown":
    print(f" \\U0001f4c5  Uploaded : {{date_fmt}}")
print(f" \\U0001f517  ID       : {{vid}}")
'''
    return script


# ──────────────────────────────────────────────
# Main selector
# ──────────────────────────────────────────────

def select_video(lines: list, videos: list) -> str:
    """
    Launch fzf for interactive video selection.

    *lines*  — formatted strings (index embedded as last |field)
    *videos* — raw metadata dicts in the same order

    Returns the selected line string, or empty string if cancelled.
    """
    renderer = _thumbnail_renderer()

    # 1. Write full metadata JSON to a temp file (read by preview script)
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".json",
        prefix="yt-cli-meta-",
        delete=False,
        encoding="utf-8",
    ) as mf:
        json.dump(videos, mf, ensure_ascii=False)
        meta_file = mf.name

    # 2. Write the Python preview script to a temp file
    preview_src = _build_python_preview(meta_file, renderer)
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".py",
        prefix="yt-cli-preview-",
        delete=False,
        encoding="utf-8",
    ) as sf:
        sf.write(preview_src)
        script_file = sf.name

    # 3. Build the preview command string for fzf
    #    Use sys.executable so the same Python that runs yt-cli runs the preview.
    python_exe = sys.executable
    if platform.system() == "Windows":
        # On Windows paths can have spaces — double-quote everything
        preview_cmd = f'"{python_exe}" "{script_file}" {{-1}}'
    else:
        preview_cmd = f'"{python_exe}" "{script_file}" {{-1}}'

    try:
        fzf_proc = subprocess.Popen(
            [
                "fzf",
                "--height=90%",
                "--layout=reverse",
                "--border",
                "--prompt=\U0001f3ac YouTube \u276f ",
                "--preview", preview_cmd,
                "--delimiter=|",
                "--preview-window=right:55%:wrap",
                "--bind=scroll-up:up,scroll-down:down,shift-up:preview-page-up,shift-down:preview-page-down,ctrl-up:preview-up,ctrl-down:preview-down,alt-up:preview-up,alt-down:preview-down",
                "--ansi",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            # Explicit UTF-8 — fixes cp1252 crash on Windows for Unicode titles
            encoding="utf-8",
            errors="replace",
        )
        input_text = "\n".join(lines)
        stdout, _ = fzf_proc.communicate(input_text)
        return stdout.strip()
    finally:
        for path in (meta_file, script_file):
            try:
                os.remove(path)
            except OSError:
                pass
