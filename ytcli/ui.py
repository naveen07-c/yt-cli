import subprocess


def select_video(lines):

    preview_script = r'''
id=$(echo {} | awk -F'|' '{print $NF}')

json=$(yt-dlp --skip-download --dump-json https://youtube.com/watch?v=$id 2>/dev/null)

title=$(echo "$json" | jq -r ".title")
channel=$(echo "$json" | jq -r ".channel")
views=$(echo "$json" | jq -r ".view_count")
duration=$(echo "$json" | jq -r ".duration")
date=$(echo "$json" | jq -r ".upload_date")

# format duration
h=$((duration / 3600))
m=$(((duration % 3600) / 60))
s=$((duration % 60))

if [ "$h" -gt 0 ]; then
    duration_fmt=$(printf "%d:%02d:%02d" "$h" "$m" "$s")
else
    duration_fmt=$(printf "%d:%02d" "$m" "$s")
fi

# format date YYYYMMDD -> YYYY-MM-DD
date_fmt=$(echo "$date" | sed 's/\(....\)\(..\)\(..\)/\1-\2-\3/')

echo "Title: $title"
echo
echo "Channel: $channel"
echo "Views: $views"
echo "Duration: $duration_fmt"
echo "Upload Date: $date_fmt"
'''

    fzf = subprocess.Popen(
        [
            "fzf",
            "--height=90%",
            "--layout=reverse",
            "--border",
            "--prompt=YouTube > ",
            "--preview",
            preview_script,
            "--preview-window=right:60%"
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True
    )

    stdout, _ = fzf.communicate("\n".join(lines))

    return stdout.strip()
