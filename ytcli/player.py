import os
import platform
import shutil
import subprocess
import webbrowser

def get_os_type():
    """Detects the specific OS environment, including subsystems like WSL and Termux."""
    system = platform.system().lower()
    release = platform.release().lower()
    
    # Android / Termux check
    if "linux" in system and "com.termux" in os.environ.get("PREFIX", ""):
        return "android"
        
    # Windows Subsystem for Linux (WSL) check
    if "linux" in system and ("microsoft" in release or "wsl" in release):
        return "wsl"
        
    if system == "windows":
        return "windows"
    if system == "darwin":
        return "macos"
        
    return "linux"

def open_in_browser(video_id):
    """Robustly opens a video and catches errors if no browser/app exists."""
    url = f"https://youtube.com/watch?v={video_id}"
    os_type = get_os_type()

    error_msg = f"\n[-] Error: No web browser or compatible app (like YouTube) was found on your system.\n[*] Please copy and manually open this link: {url}\n"

    try:
        if os_type == "android":
            print("[*] Termux detected. Opening in native Android app/browser...")
            result = subprocess.run(["termux-open", url], capture_output=True, text=True)
            if result.returncode != 0:
                print(error_msg)

        elif os_type == "wsl":
            print("[*] WSL detected. Opening in Windows host browser...")
            result = subprocess.run(["cmd.exe", "/c", "start", "", url], capture_output=True, text=True)
            if result.returncode != 0:
                print(error_msg)

        else:
            print("[*] Opening in default web browser...")
            success = webbrowser.open(url)
            if not success:
                print(error_msg)

    except Exception:
        print(error_msg)

def play_video(video_id, quality="720", speed="1"):
    url = f"https://youtube.com/watch?v={video_id}"
    os_type = get_os_type()

    # 1. Termux Native Routing
    if os_type == "android":
        print("[*] Termux detected. Handing off video to Android's native player...")
        try:
            subprocess.run(["termux-open", url])
        except KeyboardInterrupt:
            pass
        return

    # 2. Fallback if mpv is missing
    if shutil.which("mpv") is None:
        print("[!] mpv player not found. Falling back to default web browser...")
        open_in_browser(video_id)
        return

    # 3. Standard mpv playback with aggressive caching for pause stability
    fmt = "best" if quality == "best" else f"bestvideo[height<={quality}]+bestaudio/best"

    try:
        print("[*] Starting video playback... (Press 'q' to quit, 'space' to pause)")
        subprocess.run([
            "mpv",
            "--ytdl-format=" + fmt,
            "--speed=" + speed,
            "--cache=yes",
            "--demuxer-max-bytes=1000M",
            "--demuxer-readahead-secs=300",
            url
        ])
    except KeyboardInterrupt:
        print("\n[*] Playback stopped by user.")

def play_audio(video_id):
    url = f"https://youtube.com/watch?v={video_id}"
    
    # Fallback if mpv is missing
    if shutil.which("mpv") is None:
        print("[!] mpv player not found. Falling back to default web browser...")
        open_in_browser(video_id)
        return

    try:
        print("[*] Starting audio playback... (Press 'q' to quit, 'space' to pause)")
        subprocess.run([
            "mpv",
            "--force-window=no",
            "--no-video",
            "--cache=yes",
            "--demuxer-max-bytes=500M",
            "--demuxer-readahead-secs=600",
            url
        ])
    except KeyboardInterrupt:
        print("\n[*] Audio playback stopped by user.")

def download_video(video_id):
    url = f"https://youtube.com/watch?v={video_id}"
    
    try:
        print("[*] Starting download via yt-dlp...")
        # yt-dlp is guaranteed to be there via pip packaging
        subprocess.run(["yt-dlp", url])
        print("\n[+] Download complete!")
    except KeyboardInterrupt:
        print("\n[*] Download cancelled by user.")
