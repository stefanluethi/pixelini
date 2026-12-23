"""Downloads YouTube videos with yt-dlp."""

import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from weartube import WeartubeError

_HOSTS = ("youtube.com", "youtu.be")


class SourceError(WeartubeError):
    """The video cannot be downloaded."""


def is_url(text: str) -> bool:
    return text.lower().startswith(("http://", "https://"))


def check_url(url: str) -> None:
    """Accepts only plain http(s) links to YouTube."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        plain = parts.username is None and parts.password is None and parts.port in (None, 80, 443)
    except ValueError:
        host, plain = "", False
    plain = plain and url.isprintable() and not any(c in url for c in " \\")
    if not (is_url(url) and plain and any(host == h or host.endswith("." + h) for h in _HOSTS)):
        raise SourceError("Only http(s) links to youtube.com or youtu.be are supported.")


def fetch(url: str, dest_dir, progress=None) -> Path:
    """Downloads the video without sound into dest_dir and returns the file.

    progress, if given, is called with the downloaded fraction 0..1.
    """
    check_url(url)
    dest = Path(dest_dir).absolute()
    dest.mkdir(parents=True, exist_ok=True)
    command = [
        "yt-dlp", "--ignore-config", "--no-playlist", "--restrict-filenames",
        "--match-filters", "!is_live",  # a live stream would never end
        "-f", "bv/b", "-S", "res:480",  # best without sound up to 480p, else the next larger
        "--paths", str(dest), "-o", "%(id)s.%(ext)s",
        "--quiet", "--progress", "--newline",
        "--progress-template", "download:WT_PROGRESS %(progress._percent_str)s",
        "--print", "after_move:WT_FILE %(filepath)s",
        "--", url,
    ]  # fmt: skip
    path = error = None
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )  # fmt: skip
    except FileNotFoundError:
        raise SourceError("yt-dlp is not installed.") from None
    try:
        for line in process.stdout:
            kind, _, value = line.strip().partition(" ")
            if kind == "WT_FILE":
                path = Path(value)
            elif kind == "WT_PROGRESS" and progress:
                try:
                    progress(min(1.0, float(value.strip().rstrip("%")) / 100))
                except ValueError:
                    pass  # size unknown
            elif kind == "ERROR:":
                error = value
    except BaseException:
        process.kill()
        raise
    finally:
        process.stdout.close()
        process.wait()
    if process.returncode != 0:
        raise SourceError(f"The download failed: {error or 'yt-dlp gave no reason'}")
    if path is None or not path.is_file():
        raise SourceError("The download gave no video, live streams are not supported.")
    return path
