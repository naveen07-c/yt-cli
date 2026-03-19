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
import subprocess
import sys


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
# Per-platform install helpers
# ──────────────────────────────────────────────

def _linux_package_manager():
    for mgr in ["apt", "dnf", "pacman", "zypper", "apk"]:
        if shutil.which(mgr):
            return mgr
    return None


def _install_linux(pkg: str) -> None:
    mgr = _linux_package_manager()
    if mgr == "apt":
        subprocess.run(["sudo", "apt", "install", "-y", pkg])
    elif mgr == "dnf":
        subprocess.run(["sudo", "dnf", "install", "-y", pkg])
    elif mgr == "pacman":
        subprocess.run(["sudo", "pacman", "-S", "--noconfirm", pkg])
    elif mgr == "zypper":
        subprocess.run(["sudo", "zypper", "install", "-y", pkg])
    elif mgr == "apk":
        subprocess.run(["sudo", "apk", "add", pkg])
    else:
        print(f"  ✗ No supported package manager found. Install '{pkg}' manually.")
        sys.exit(1)


def _install_macos(pkg: str) -> None:
    if shutil.which("brew"):
        subprocess.run(["brew", "install", pkg])
    else:
        print(
            f"\n  ✗ Homebrew not found. Install it from https://brew.sh then run:\n"
            f"       brew install {pkg}\n"
        )
        sys.exit(1)


def _install_windows(pkg: str) -> None:
    if shutil.which("scoop"):
        subprocess.run(["scoop", "install", pkg])
    elif shutil.which("winget"):
        subprocess.run(["winget", "install", "--id", pkg, "-e"])
    else:
        print(
            f"\n  ✗ Neither scoop nor winget found.\n"
            f"  Install '{pkg}' manually:\n"
            f"    • scoop  → https://scoop.sh  then: scoop install {pkg}\n"
            f"    • winget → Windows App Installer from the Microsoft Store\n"
        )
        sys.exit(1)


def _install_termux(pkg: str) -> None:
    subprocess.run(["pkg", "install", "-y", pkg])


# ──────────────────────────────────────────────
# Generic ensure_tool
# ──────────────────────────────────────────────

def ensure_tool(tool: str, packages: dict, optional: bool = False) -> bool:
    """
    Check that *tool* is in PATH. If not, install using the package name
    appropriate for the current OS.

    *packages* is a dict:  { 'Linux': 'pkg', 'Darwin': 'pkg', 'Windows': 'pkg', 'Termux': 'pkg' }

    Returns True if the tool is available (or was installed), False if optional and unavailable.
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

    print(f"  → '{tool}' not found. Installing '{pkg}' …")
    if sys_name == "Termux":
        _install_termux(pkg)
    elif sys_name == "Linux":
        _install_linux(pkg)
    elif sys_name == "Darwin":
        _install_macos(pkg)
    elif sys_name == "Windows":
        _install_windows(pkg)

    return shutil.which(tool) is not None


# ──────────────────────────────────────────────
# Main dependency check
# ──────────────────────────────────────────────

def check_dependencies() -> None:
    """Verify all required (and optional) tools are present."""
    print("  Checking dependencies …")

    # Required tools
    ensure_tool("fzf", {
        "Linux":   "fzf",
        "Darwin":  "fzf",
        "Windows": "fzf",
        "Termux":  "fzf",
    })

    ensure_tool("mpv", {
        "Linux":   "mpv",
        "Darwin":  "mpv",
        "Windows": "mpv",
        "Termux":  "mpv",
    })

    # yt-dlp via pip (cross-platform)
    if shutil.which("yt-dlp") is None:
        print("  → 'yt-dlp' not found. Installing via pip …")
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "yt-dlp"])

    # Python package 'emoji' for handling unsupported characters
    try:
        import emoji  # noqa: F401
    except ImportError:
        print("  → 'emoji' package not found. Installing via pip …")
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "emoji"])


    # On Android/Termux: check for mpv-android APK (for real video playback)
    if _is_termux():
        _check_mpv_android_apk()

    # Optional: chafa for thumbnail rendering in the preview pane
    ensure_tool("chafa", {
        "Linux":   "chafa",
        "Darwin":  "chafa",
        "Termux":  "chafa",
    }, optional=True)

    print("  ✓ All dependencies satisfied.\n")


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
