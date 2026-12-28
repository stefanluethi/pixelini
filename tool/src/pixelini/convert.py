"""Video file to 1-bit clip. ffmpeg decodes, crops and scales; numpy does the rest."""

import json
import math
import os
import subprocess
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from pixelini import PixeliniError
from pixelini.clipformat import HEIGHT, MAX_FRAMES, TICKS_PER_S, WIDTH, encode_clip, frame_period

DITHERS = ("bayer4", "bayer8", "floyd", "threshold")


class ConvertError(PixeliniError, ValueError):
    """The video or the settings cannot be used."""


@dataclass
class ConvertSettings:
    """load_gray uses fps, start, duration and crop_*; to_mono uses brightness to dither."""

    fps: float = 10.0
    start: float = 0.0  # seconds
    duration: float = 10.0  # seconds
    crop_zoom: float = 1.0  # 1 = largest square that fits, 2 = half of that, ...
    crop_x: float = 0.5  # centre of the crop as a fraction of the picture width,
    crop_y: float = 0.5  # and height; moved inwards where the crop would leave the picture
    brightness: float = 0.0  # added to the grey level, -1..1
    contrast: float = 1.0  # factor around mid grey
    gamma: float = 1.0  # above 1 brightens the mid tones
    sharpness: float = 0.0  # strength of the unsharp mask
    invert: bool = False
    dither: str = "bayer4"  # one of DITHERS
    loop_start_s: float = 0.0  # seconds from the start of the clip
    skip_threshold: int = 0  # changed pixels per line that may be ignored

    def validate(self) -> None:
        limits = {
            "fps": (1, 30), "start": (0, math.inf), "duration": (0, math.inf),
            "crop_zoom": (1, 100), "crop_x": (0, 1), "crop_y": (0, 1),
            "brightness": (-1, 1), "contrast": (0, 100), "gamma": (0.01, 100), "sharpness": (0, 100),
            "loop_start_s": (0, math.inf), "skip_threshold": (0, WIDTH),
        }  # fmt: skip
        for name, (low, high) in limits.items():
            value = getattr(self, name)
            if not (math.isfinite(value) and low <= value <= high):
                allowed = f"at least {low}" if high == math.inf else f"between {low} and {high}"
                raise ConvertError(f"The setting {name} must be {allowed}, not {value:g}.")
        if self.dither not in DITHERS:
            raise ConvertError(f"The setting dither must be one of {', '.join(DITHERS)}, not {self.dither}.")
        if self.frame_limit > MAX_FRAMES:
            raise ConvertError(f"The clip would have {self.frame_limit} frames, but at most {MAX_FRAMES} are possible.")

    @property
    def frame_limit(self) -> int:
        """Number of frames in `duration`; the video may end earlier."""
        return max(1, math.floor(self.duration * self.fps + 1e-6))


def run_ffmpeg(command: list[str], action: str, stdin: bytes | None = None) -> bytes:
    """Runs ffmpeg or ffprobe and returns its output; failures become one sentence."""
    try:
        feed = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
        result = subprocess.run(command, capture_output=True, **feed)
    except FileNotFoundError:
        raise ConvertError(f"{command[0]} is not installed.") from None
    if result.returncode != 0:
        lines = result.stderr.decode(errors="replace").strip().splitlines()
        raise ConvertError(f"{command[0]} could not {action}: {lines[-1].strip() if lines else 'unknown error'}")
    return result.stdout


def _file_url(path) -> str:
    """Keeps ffmpeg from reading a file name as an option or another protocol."""
    if not os.path.isfile(path):
        raise ConvertError(f"There is no file {path}.")
    return "file:" + os.path.abspath(path)


def _number(text, default=0.0) -> float:
    """Parses '25', '30000/1001' and '4:3'; missing or undefined values give the default."""
    try:
        return float(Fraction(str(text).replace(":", "/"))) or default
    except (ValueError, ZeroDivisionError):
        return default


def probe(path) -> dict:
    """duration (0 if unknown, e.g. for images), width and height as displayed, and fps."""
    output = run_ffmpeg(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-show_format", "-of", "json",
         _file_url(path)],
        f"read {path}",
    )  # fmt: skip
    info = json.loads(output)
    if not info.get("streams"):
        raise ConvertError(f"{path} contains no video.")
    stream = info["streams"][0]
    width, height = stream["width"] * _number(stream.get("sample_aspect_ratio"), 1.0), stream["height"]
    rotation = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    if round(float(rotation) / 90) % 2:
        width, height = height, width
    return {
        "duration": _number(stream.get("duration")) or _number(info.get("format", {}).get("duration")),
        "width": round(width),
        "height": round(height),
        "fps": _number(stream.get("avg_frame_rate")) or _number(stream.get("r_frame_rate")),
    }


def load_gray(path, settings: ConvertSettings) -> np.ndarray:
    """The cropped and scaled frames as uint8 [N,128,128]; N is smaller if the video ends early."""
    settings.validate()
    # ffmpeg applies rotation metadata itself. The crop is square on screen, so its width in
    # pixels depends on the pixel aspect ratio (sar).
    side = f"min(iw*sar,ih)/{settings.crop_zoom:.6f}"
    filters = [
        f"fps={TICKS_PER_S}/{frame_period(settings.fps)}",
        "scale=out_range=full",
        "format=gray",
        f"crop=w='max(1,{side}/sar)':h='max(1,{side})'"
        f":x='clip(iw*{settings.crop_x:.6f}-ow/2,0,iw-ow)':y='clip(ih*{settings.crop_y:.6f}-oh/2,0,ih-oh)'",
        f"scale={WIDTH}:{HEIGHT}:flags=area",
    ]
    # Older versions of ffmpeg (6.1) round a single picture down to no frame at all, unless told to pass it on.
    for rounding in ("", ":eof_action=pass"):
        output = run_ffmpeg(
            ["ffmpeg", "-v", "error", "-ss", f"{settings.start:.6f}", "-i", _file_url(path), "-map", "0:v:0",
             "-vf", ",".join([filters[0] + rounding, *filters[1:]]), "-frames:v", str(settings.frame_limit),
             "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            f"read {path}",
        )  # fmt: skip
        count = len(output) // (WIDTH * HEIGHT)
        if count:
            break
    if count == 0:
        raise ConvertError(f"There is no picture at {settings.start:g} s, the video is probably shorter.")
    return np.frombuffer(output, np.uint8, count * WIDTH * HEIGHT).reshape(count, HEIGHT, WIDTH)


def read_frames(path, start, rate, count, x, y, w, h, out_w, out_h) -> bytes:
    """Grey frames of the area at (x, y) with size w x h, in pixels as probe() counts them, scaled to
    out_w x out_h bytes each. For the browser UI, which crops and dithers by itself."""
    area = (
        f"crop=w='clip({w:.3f}/sar,1,iw)':h='clip({h:.3f},1,ih)'"
        f":x='clip({x:.3f}/sar,0,iw-ow)':y='clip({y:.3f},0,ih-oh)'"
    )
    filters = [f"fps={rate:.6f}", "scale=out_range=full", "format=gray", area, f"scale={out_w}:{out_h}:flags=area"]
    return run_ffmpeg(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.6f}", "-i", _file_url(path), "-map", "0:v:0",
         "-vf", ",".join(filters), "-frames:v", str(count), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        f"read {path}",
    )  # fmt: skip


def _bayer(size: int) -> np.ndarray:
    """Thresholds in 0..1 (exclusive) for ordered dithering, tiled over the screen."""
    matrix = np.zeros((1, 1))
    while len(matrix) < size:
        matrix = np.block([[4 * matrix, 4 * matrix + 2], [4 * matrix + 3, 4 * matrix + 1]])
    return np.tile((matrix + 0.5) / size**2, (HEIGHT // size, WIDTH // size)).astype(np.float32)


def _floyd_steinberg(level: np.ndarray) -> np.ndarray:
    """Error diffusion, pixel by pixel but for all frames at once."""
    # One spare column on each side and one spare row take the error that leaves the picture.
    rest = np.zeros((HEIGHT + 1, WIDTH + 2, len(level)), np.float32)
    rest[:HEIGHT, 1:-1] = level.transpose(1, 2, 0)
    mono = np.empty((HEIGHT, WIDTH, len(level)), bool)
    for y in range(HEIGHT):
        row, below = rest[y], rest[y + 1]
        for x in range(1, WIDTH + 1):
            white = row[x] >= 0.5
            mono[y, x - 1] = white
            error = (row[x] - white) * (1 / 16)
            row[x + 1] += error * 7
            below[x - 1] += error * 3
            below[x] += error * 5
            below[x + 1] += error
    return mono.transpose(2, 0, 1)


def _adjust(gray: np.ndarray, settings: ConvertSettings) -> np.ndarray:
    """Grey levels 0..1 after all adjustments. Default settings change nothing."""
    level = gray.astype(np.float32) / 255
    if settings.sharpness:
        padded = np.pad(level, ((0, 0), (1, 1), (1, 1)), "edge")
        rows = (padded[:, :-2] + 2 * padded[:, 1:-1] + padded[:, 2:]) / 4
        blurred = (rows[:, :, :-2] + 2 * rows[:, :, 1:-1] + rows[:, :, 2:]) / 4
        level += settings.sharpness * (level - blurred)
    if settings.contrast != 1:
        level = (level - 0.5) * settings.contrast + 0.5
    level = np.clip(level + settings.brightness, 0, 1)
    if settings.gamma != 1:
        level **= 1 / settings.gamma
    return 1 - level if settings.invert else level


def to_mono(gray: np.ndarray, settings: ConvertSettings) -> np.ndarray:
    """Adjusts and dithers grey frames into bool [N,128,128], True = white."""
    settings.validate()
    mono = np.empty(gray.shape, bool)
    for i in range(0, len(gray), 256):  # in blocks, to limit memory
        level = _adjust(gray[i : i + 256], settings)
        if settings.dither == "floyd":
            mono[i : i + 256] = _floyd_steinberg(level)
        elif settings.dither == "threshold":
            mono[i : i + 256] = level >= 0.5
        else:
            mono[i : i + 256] = level > _bayer(int(settings.dither[5:]))
    return mono


def encode(mono: np.ndarray, settings: ConvertSettings) -> bytes:
    """Encodes the result of to_mono with the loop and skip settings."""
    loop_start = round(settings.loop_start_s * settings.fps)
    if loop_start >= len(mono):
        raise ConvertError(
            f"The loop start at {settings.loop_start_s:g} s is after the end of the clip, "
            f"which is {len(mono) / settings.fps:.1f} s long."
        )
    return encode_clip(mono, settings.fps, loop_start, settings.skip_threshold)


def convert(path, settings: ConvertSettings) -> bytes:
    """The finished clip file for a video file."""
    return encode(to_mono(load_gray(path, settings), settings), settings)
