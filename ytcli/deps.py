"""
ytcli/deps.py
Cross-platform dependency checker and installer.

Supported environments:
  - Linux (apt, dnf, pacman)
  - macOS (Homebrew)
  - Windows (winget, scoop — or manual instructions)
  - Termux (pkg)
"""

import os
import platform
import shutil
import importlib.util
import subprocess


# ──────────────────────────────────────────────
# Environment detection
# ──────────────────────────────────────────────

def _is_termux() -> bool:
    prefix = os.environ.get("PREFIX", "")
    return "com.termux" in prefix or "/data/data/com.termux" in prefix


def _system() -> str:
    """Return 'Termux', 'Linux', 'Darwin', or 'Windows'."""
    if _is_termux():
        return "Termux"
    return platform.system()


# ──────────────────────────────────────────────
# Dependency guidance
# ──────────────────────────────────────────────

def _linux_package_manager():
    for mgr in ["apt", "dnf", "pacman", "zypper", "apk"]:
        if shutil.which(mgr):
            return mgr
    return None


def ensure_tool(tool: str, packages: dict, optional: bool = False) -> bool:
    """
    Check that *tool* is in PATH and print a manual install hint if needed.

    *packages* is a dict:  { 'Linux': 'pkg', 'Darwin': 'pkg', 'Windows': 'pkg', 'Termux': 'pkg' }

    Returns True if the tool is available, otherwise False. This command never
    installs software or invokes a package manager.
    """
    if shutil.which(tool):
        return True

    sys_name = _system()
    pkg = packages.get(sys_name)

    if optional:
        return False

    if pkg is None:
        print(f"  ℹ  '{tool}' is not available on {sys_name}. Skipping.")
        return False

    if sys_name == "Termux":
        hint = f"pkg install {pkg}"
    elif sys_name == "Darwin":
        hint = f"brew install {pkg}"
    elif sys_name == "Windows":
        hint = f"Install '{pkg}' with your preferred package manager."
    else:
        hint = f"Install '{pkg}' with your system package manager."
    print(f"  ✗ '{tool}' is required. Install it manually: {hint}")
    return False


# ──────────────────────────────────────────────
# Main dependency check
# ──────────────────────────────────────────────

def check_dependencies() -> bool:
    """Verify required tools without making changes to the system."""
    print("  Checking dependencies …")

    # Required tools
    fzf_ok = ensure_tool("fzf", {
        "Linux":   "fzf",
        "Darwin":  "fzf",
        "Windows": "fzf",
        "Termux":  "fzf",
    })

    mpv_ok = ensure_tool("mpv", {
        "Linux":   "mpv",
        "Darwin":  "mpv",
        "Windows": "mpv",
        "Termux":  "mpv",
    })

    ytdlp_ok = importlib.util.find_spec("yt_dlp") is not None
    if not ytdlp_ok:
        print("  ✗ Python package 'yt-dlp' is required. Install it with: pip install ytplay-cli")


    # On Android/Termux: check for mpv-android APK (for real video playback)
    if _is_termux():
        _check_mpv_android_apk()

    # Optional: chafa for thumbnail rendering in the preview pane
    ensure_tool("chafa", {
        "Linux":   "chafa",
        "Darwin":  "chafa",
        "Termux":  "chafa",
    }, optional=True)

    ok = fzf_ok and mpv_ok and ytdlp_ok
    print("  ✓ All required dependencies are available.\n" if ok else "  Install the missing dependencies and try again.\n")
    return ok


def _check_mpv_android_apk() -> None:
    """
    On Android/Termux, check whether any supported mpv APK is installed.
    The Termux-built mpv has no working video output (--vo fails).
    The solution is an mpv APK launched via 'am start' Intent.
    """
    known = [
        ("is.xyz.mpv",              "mpv-android (Play Store / F-Droid)"),
        ("live.mehiz.mpvkt",        "mpvKt (Play Store)"),
        ("com.devxiny.mpv.android", "MPV Player by devxiny (Play Store)"),
    ]
    try:
        res = subprocess.run(
            ["pm", "list", "packages"],
            capture_output=True, text=True, timeout=8
        )
        installed = res.stdout
        for pkg, label in known:
            if pkg in installed:
                print(f"  ✓ {label} detected ({pkg}).")
                return
        # None found
        print(
            "\n  ⚠  No supported mpv APK detected.\n"
            "     Video playback requires an mpv app installed from the Play Store.\n"
            "     Supported apps (install any one):\n"
            "       • mpv-android  — search 'mpv-android' on Play Store\n"
            "       • mpvKt        — search 'mpvKt' on Play Store\n"
            "     Without one, yt-cli will fall back to audio-only mode.\n"
        )
    except Exception:
        pass
