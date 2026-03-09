import subprocess


def play_video(video_id, quality="720", speed="1"):

    url = f"https://youtube.com/watch?v={video_id}"

    if quality == "best":
        fmt = "best"
    else:
        fmt = f"bestvideo[height<={quality}]+bestaudio/best"

    subprocess.run([
        "mpv",
        "--ytdl-format=" + fmt,
        "--speed=" + speed,
        url
    ])



def play_audio(video_id):

    url = f"https://youtube.com/watch?v={video_id}"

    subprocess.run([
        "mpv",
        "--force-window=yes",
        "--no-video",
        url
    ])


def download_video(video_id):

    url = f"https://youtube.com/watch?v={video_id}"

    subprocess.run([
        "yt-dlp",
        url
    ])
