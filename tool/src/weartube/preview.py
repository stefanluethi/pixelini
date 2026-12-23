"""Preview files that show exactly what the device will show."""

from fractions import Fraction
from pathlib import Path

import numpy as np

from weartube.clipformat import TICKS_PER_S, parse_clip, render_clip
from weartube.convert import ConvertError, run_ffmpeg

SHEET_FRAMES, SHEET_COLUMNS, SHEET_GAP = 20, 5, 4


def contact_sheet(frames: np.ndarray) -> np.ndarray:
    """Up to 20 evenly spaced frames, left to right and top to bottom, on grey."""
    picked = frames[np.linspace(0, len(frames) - 1, min(len(frames), SHEET_FRAMES)).round().astype(int)]
    _, height, width = picked.shape
    columns = min(len(picked), SHEET_COLUMNS)
    rows = -(-len(picked) // columns)
    row_step, column_step = height + SHEET_GAP, width + SHEET_GAP
    sheet = np.full((rows * row_step + SHEET_GAP, columns * column_step + SHEET_GAP), 128, np.uint8)
    for i, frame in enumerate(picked):
        y = SHEET_GAP + i // columns * row_step
        x = SHEET_GAP + i % columns * column_step
        sheet[y : y + height, x : x + width] = frame * np.uint8(255)
    return sheet


def write_preview(data: bytes, path, scale: int = 0) -> None:
    """Writes a .gif or .mp4 of one pass, or a .png contact sheet. scale 0 = automatic."""
    kind = Path(path).suffix.lower()
    if kind not in (".gif", ".mp4", ".png"):
        raise ConvertError("The preview file must end in .gif, .mp4 or .png.")
    period = round(TICKS_PER_S / parse_clip(data).fps)
    frames = render_clip(data)[:-1]
    if kind == ".png":
        images = contact_sheet(frames)[None]
        scale = scale or 2
    else:
        images = frames * np.uint8(255)
        scale = scale or 4
    options = {
        ".gif": [],
        ".mp4": ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", "-movflags", "+faststart"],
        ".png": ["-frames:v", "1", "-update", "1"],
    }[kind]
    _, height, width = images.shape
    run_ffmpeg(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{width}x{height}",
         "-r", str(Fraction(TICKS_PER_S, period)), "-i", "-", "-vf", f"scale=iw*{scale}:ih*{scale}:flags=neighbor",
         *options, "file:" + str(Path(path).absolute())],
        f"write {path}", images.tobytes(),
    )  # fmt: skip
