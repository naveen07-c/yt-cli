import re


_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def safe_display_text(value) -> str:
    """Return text suitable for a terminal, without control sequences."""
    return _CONTROL_CHARS.sub("", str(value or ""))


def format_duration(seconds):
    """
    Convert seconds to YouTube-like format:
    HH:MM:SS or MM:SS
    """

    if seconds is None:
        return "??:??"

    seconds = int(seconds)

    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)

    if hours > 0:
        return f"{hours}:{minutes:02d}:{sec:02d}"

    return f"{minutes}:{sec:02d}"


def format_views(v):
    """
    Convert views to readable format
    """

    if not v:
        return "0"

    if v >= 1_000_000:
        return f"{v/1_000_000:.1f}M"

    if v >= 1_000:
        if v >= 999_500:
            return f"{v/1_000_000:.1f}M"
        return f"{v/1_000:.1f}K"

    return str(v)
