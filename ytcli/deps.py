import shutil
import subprocess
import sys


def detect_package_manager():

    managers = ["apt", "dnf", "pacman"]

    for m in managers:
        if shutil.which(m):
            return m

    return None


def install_package(pkg):

    manager = detect_package_manager()

    if manager == "apt":
        subprocess.run(["sudo", "apt", "install", "-y", pkg])

    elif manager == "dnf":
        subprocess.run(["sudo", "dnf", "install", "-y", pkg])

    elif manager == "pacman":
        subprocess.run(["sudo", "pacman", "-S", "--noconfirm", pkg])

    else:
        print("No supported package manager found.")
        sys.exit(1)


def ensure_tool(tool, package):

    if shutil.which(tool) is None:

        print(f"{tool} not found. Installing {package}...")
        install_package(package)


def check_dependencies():

    ensure_tool("fzf", "fzf")
    ensure_tool("mpv", "mpv")
    ensure_tool("jq", "jq")

    if shutil.which("yt-dlp") is None:

        print("Installing yt-dlp via pip...")
        subprocess.run([sys.executable, "-m", "pip", "install", "yt-dlp"])
