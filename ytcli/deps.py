import os
import platform
import shutil
import subprocess
import sys

def detect_environment():
    """Detects the OS and the best available package manager."""
    system = platform.system().lower()
    
    # Android / Termux check
    if "linux" in system and "com.termux" in os.environ.get("PREFIX", ""):
        return "android", "pkg"
        
    if system == "windows":
        for mgr in ["winget", "choco", "scoop"]:
            if shutil.which(mgr): return "windows", mgr
        return "windows", None
        
    if system == "darwin":
        if shutil.which("brew"): return "macos", "brew"
        return "macos", None
        
    if "linux" in system:
        for mgr in ["apt", "dnf", "pacman"]:
            if shutil.which(mgr): return "linux", mgr
        return "linux", None
        
    return "unknown", None

def install_dependency(pkg, os_type, manager):
    """Executes the correct install command based on the OS and package manager."""
    print(f"\n[*] ytplay-cli needs '{pkg}'. Attempting auto-install via {manager}...")
    
    try:
        if manager == "winget":
            # Windows Winget
            subprocess.run(["winget", "install", "-e", "--id", pkg], check=True)
        elif manager == "choco":
            subprocess.run(["choco", "install", "-y", pkg], check=True)
        elif manager == "brew":
            # macOS Homebrew
            subprocess.run(["brew", "install", pkg], check=True)
        elif manager == "pkg":
            # Android Termux
            subprocess.run(["pkg", "install", "-y", pkg], check=True)
        elif manager == "apt":
            # Debian/Ubuntu
            subprocess.run(["sudo", "apt", "install", "-y", pkg], check=True)
        elif manager == "dnf":
            # Fedora
            subprocess.run(["sudo", "dnf", "install", "-y", pkg], check=True)
        elif manager == "pacman":
            # Arch Linux
            subprocess.run(["sudo", "pacman", "-S", "--noconfirm", pkg], check=True)
            
        print(f"[+] Successfully installed {pkg}!")
        return True
    except subprocess.CalledProcessError:
        print(f"[-] Failed to automatically install {pkg}. Please install it manually.")
        return False

def check_dependencies():
    """Checks for required tools and auto-installs them on first run."""
    # yt-dlp is handled by pip via pyproject.toml. jq is removed to fix UI lag.
    required_tools = ["fzf", "mpv"]
    missing_tools = [tool for tool in required_tools if shutil.which(tool) is None]

    if missing_tools:
        os_type, manager = detect_environment()
        
        if not manager:
            print(f"\n[-] Missing dependencies: {', '.join(missing_tools)}")
            print("[-] No supported package manager found. Please install them manually.")
            sys.exit(1)
            
        print("\n--- ytplay-cli First-Run Setup ---")
        for tool in missing_tools:
            # Note: winget sometimes needs specific IDs, but for fzf/mpv, the names usually map correctly.
            # We map 'fzf' to 'junegunn.fzf' for winget to be safe.
            install_name = "junegunn.fzf" if (manager == "winget" and tool == "fzf") else tool
            install_name = "mpv.net" if (manager == "winget" and tool == "mpv") else install_name
            
            install_dependency(install_name, os_type, manager)
        print("-----------------------------------\n")
