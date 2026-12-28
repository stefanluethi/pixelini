"""The .wtv clip format (docs/interfaces.md): encoder, validating parser and renderer.

The encoder follows what the screen really shows. With ``skip_threshold`` > 0 a line is left
alone while at most that many of its pixels are wrong, under two rules that bound the error:

* Refresh rule: a line that has been wrong for one second of playback is sent anyway.
* The loop start frame is always exact, so every pass of the loop begins without errors.
"""

import math
import struct
import zlib
from dataclasses import dataclass

import numpy as np

from pixelini import PixeliniError

WIDTH = HEIGHT = 128
MAX_SIZE = 0xF0000
MAX_FRAMES = 65535
TICKS_PER_S = 32768
MIN_PERIOD, MAX_PERIOD = 546, 65535

_HEADER = struct.Struct("<4sHHIIHHHHHHI")
_ENTRY = np.dtype([("offset", "<u4"), ("lines", "<u2"), ("zero", "<u2")])
_MAGIC = b"WTUB"
_LINE_BYTES = 18
_FLAGS_OFFSET = 26
_ROTATED = 1  # header flag: every display update is rotated by 180 degrees

_REVERSED_BITS = np.packbits(np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1), axis=1, bitorder="little")[:, 0]


class ClipError(PixeliniError, ValueError):
    """The clip is invalid or cannot be encoded."""


@dataclass(frozen=True)
class Clip:
    fps: float
    frame_count: int
    loop_start: int
    line_counts: list[int]  # frame_count + 1 entries
    size: int
    rotated: bool = False


def frame_period(fps: float) -> int:
    """Frame period in 1/32768 s."""
    if not (math.isfinite(fps) and fps > 0 and MIN_PERIOD <= round(TICKS_PER_S / fps) <= MAX_PERIOD):
        raise ClipError(f"A frame rate of {fps:g} fps is not possible, use 1 to 30 fps.")
    return round(TICKS_PER_S / fps)


# --- Encoder ---------------------------------------------------------------------------------


def encode_clip(frames, fps, loop_start=0, skip_threshold=0) -> bytes:
    """Encodes bool frames [N,128,128] (True = white) into a clip file."""
    frames = np.asarray(frames, dtype=bool)
    if frames.ndim != 3 or frames.shape[1:] != (HEIGHT, WIDTH):
        raise ClipError(f"Frames must be 128x128 pixels, not an array of shape {frames.shape}.")
    count = len(frames)
    if not 1 <= count <= MAX_FRAMES:
        raise ClipError(f"A clip needs 1 to {MAX_FRAMES} frames, this one has {count}.")
    if not 0 <= loop_start < count:
        raise ClipError(f"The loop start (frame {loop_start}) must be one of the clip's {count} frames.")
    if skip_threshold < 0:
        raise ClipError("The number of skipped pixels cannot be negative.")
    period = frame_period(fps)

    packed = np.packbits(frames, axis=2, bitorder="little")
    updates = _encode_updates(packed, TICKS_PER_S / period, loop_start, skip_threshold)
    size = _file_size(updates)
    if size > MAX_SIZE:
        raise ClipError(_too_large_message(packed, updates, size, period, loop_start, skip_threshold))

    table = np.zeros(count + 1, _ENTRY)
    offset = _HEADER.size + table.nbytes
    for entry, update in zip(table, updates):
        if update:
            entry["offset"] = offset
            entry["lines"] = len(update) // _LINE_BYTES
            offset += len(update)
    body = table.tobytes() + b"".join(updates)
    header = _HEADER.pack(
        _MAGIC, 1, _HEADER.size, size, zlib.crc32(body),
        WIDTH, HEIGHT, count, period, loop_start, 0, _HEADER.size,
    )  # fmt: skip
    return header + body


def _encode_updates(packed, fps, loop_start, skip_threshold) -> list[bytes]:
    """The count + 1 display updates for packed frames [N,128,16]."""
    refresh_after = max(1, round(fps))
    updates = [_display_update(packed[0], np.arange(HEIGHT))]
    screen = packed[0].copy()
    loop_screen = screen.copy()
    wrong_for = np.zeros(HEIGHT, int)  # consecutive frames each line has been shown wrong
    for i in range(1, len(packed)):
        wrong_pixels = np.bitwise_count(packed[i] ^ screen).sum(axis=1)
        allowed = 0 if i == loop_start else skip_threshold
        send = (wrong_pixels > allowed) | ((wrong_pixels > 0) & (wrong_for >= refresh_after))
        wrong_for = np.where(send | (wrong_pixels == 0), 0, wrong_for + 1)
        screen[send] = packed[i][send]
        updates.append(_display_update(screen, np.flatnonzero(send)))
        if i == loop_start:
            loop_screen = screen.copy()
    # Back to the loop start, exactly.
    updates.append(_display_update(loop_screen, np.flatnonzero((loop_screen != screen).any(axis=1))))
    return updates


def _display_update(screen, lines) -> bytes:
    if len(lines) == 0:
        return b""
    records = np.zeros((len(lines), _LINE_BYTES), np.uint8)
    records[:, 0] = lines + 1
    records[:, 1:17] = screen[lines]
    return b"\x01" + records.tobytes() + b"\x00"


def _file_size(updates) -> int:
    return _HEADER.size + _ENTRY.itemsize * len(updates) + sum(map(len, updates))


def _too_large_message(packed, updates, size, period, loop_start, skip_threshold) -> str:
    fps = TICKS_PER_S / period
    count = len(packed)
    full_update = 2 + HEIGHT * _LINE_BYTES

    # The first k frames encode as they do now, followed by a loop entry of at most a full
    # update. Moving a loop start that no longer fits can cost one more full update.
    sizes = np.cumsum([_ENTRY.itemsize + len(u) for u in updates[:-1]])
    reserve = _HEADER.size + _ENTRY.itemsize + 2 * full_update
    fitting_frames = int(np.searchsorted(sizes, MAX_SIZE - reserve, side="right"))
    seconds = math.floor(fitting_frames / fps * 10) / 10

    # Highest whole frame rate that fits, tried on the frames at hand. The margin covers a new
    # conversion picking slightly different source frames.
    best_fps = 0
    low, high = 1, math.ceil(fps) - 1
    while low <= high:
        new_fps = (low + high) // 2
        new_count = max(1, int(count * new_fps / fps))
        picked = np.minimum((np.arange(new_count) * fps / new_fps).astype(int), count - 1)
        new_loop = min(int(loop_start * new_fps / fps), new_count - 1)
        if _file_size(_encode_updates(packed[picked], new_fps, new_loop, skip_threshold)) <= 0.95 * MAX_SIZE:
            best_fps, low = new_fps, new_fps + 1
        else:
            high = new_fps - 1

    advice = f"shorten it to {seconds:.1f} s"
    if best_fps:
        advice += f" or lower the frame rate to {best_fps} fps"
    return (
        f"The clip is {size - MAX_SIZE} bytes ({100 * (size / MAX_SIZE - 1):.1f} %) too large "
        f"for the device's {MAX_SIZE} bytes, {advice}."
    )


# --- Parser ----------------------------------------------------------------------------------


def _read(data: bytes):
    """Validates everything except the loop. Returns (Clip, [(line indices, pixel bytes)])."""

    def check(ok, problem):
        if not ok:
            raise ClipError(f"This is not a valid clip file: {problem}.")

    data = bytes(data)
    check(len(data) >= _HEADER.size, "it is too short")
    (magic, version, header_size, size, crc, width, height, count, period, loop_start, flags, table_offset) = (
        _HEADER.unpack_from(data)
    )
    check(magic == _MAGIC, "it does not start with WTUB")
    check(version == 1, f"format version {version} is not supported")
    check(header_size == _HEADER.size, "the header size is wrong")
    check(size == len(data), f"it should have {size} bytes but has {len(data)}")
    check(size <= MAX_SIZE, f"it is larger than {MAX_SIZE} bytes")
    check(crc == zlib.crc32(data[_HEADER.size :]), "the checksum is wrong")
    check((width, height) == (WIDTH, HEIGHT), f"it is {width}x{height} instead of 128x128 pixels")
    check(count >= 1, "it has no frames")
    check(MIN_PERIOD <= period <= MAX_PERIOD, "the frame period is out of range")
    check(loop_start < count, "the loop start is after the last frame")
    check(flags & ~_ROTATED == 0, "a reserved header bit is not 0")
    check(table_offset == _HEADER.size, "the table offset is wrong")
    data_start = table_offset + _ENTRY.itemsize * (count + 1)
    check(data_start <= size, "the frame table is cut off")

    table = np.frombuffer(data, _ENTRY, count + 1, table_offset)
    check(table["lines"][0] == HEIGHT, "the first frame is not complete")
    updates = []
    for i, (offset, lines, reserved) in enumerate(table.tolist()):
        check(reserved == 0, f"a reserved field of table entry {i} is not 0")
        check(lines <= HEIGHT, f"table entry {i} has {lines} lines")
        if lines == 0:
            check(offset == 0, f"the empty table entry {i} has an offset")
            updates.append((np.empty(0, int), np.empty((0, 16), np.uint8)))
            continue
        end = offset + 2 + _LINE_BYTES * lines
        check(offset % 2 == 0, f"the offset of table entry {i} is odd")
        check(data_start <= offset and end <= size, f"the data of table entry {i} is outside the file")
        check(data[offset] == 1 and data[end - 1] == 0, f"the display update of table entry {i} is damaged")
        records = np.frombuffer(data, np.uint8, _LINE_BYTES * lines, offset + 1).reshape(lines, _LINE_BYTES)
        address = records[:, 0].astype(int)
        check(
            address[0] >= 1 and address[-1] <= HEIGHT and (np.diff(address) > 0).all() and not records[:, 17].any(),
            f"the lines of table entry {i} are damaged",
        )
        updates.append((address - 1, records[:, 1:17]))
    clip = Clip(TICKS_PER_S / period, count, loop_start, table["lines"].tolist(), size, bool(flags & _ROTATED))
    return clip, updates


def _screens(updates):
    """Yields the packed screen [128,16] after each table entry; the array is reused."""
    screen = np.zeros((HEIGHT, 16), np.uint8)
    for lines, pixels in updates:
        screen[lines] = pixels
        yield screen


def _parse(data):
    clip, updates = _read(data)
    loop_screen = None
    for i, screen in enumerate(_screens(updates)):
        if i == clip.loop_start:
            loop_screen = screen.copy()
    if not np.array_equal(screen, loop_screen):
        raise ClipError("This is not a valid clip file: its last update does not lead back to the loop start.")
    return clip, updates


def parse_clip(data: bytes) -> Clip:
    """Validates the whole file, including that the loop closes exactly."""
    return _parse(data)[0]


def render_clip(data: bytes) -> np.ndarray:
    """What the screen shows after each table entry, as bool [N+1,128,128]."""
    clip, updates = _parse(data)
    packed = np.empty((clip.frame_count + 1, HEIGHT, 16), np.uint8)
    for i, screen in enumerate(_screens(updates)):
        packed[i] = screen
    frames = np.unpackbits(packed, axis=2, bitorder="little").view(bool)
    return frames[:, ::-1, ::-1] if clip.rotated else frames


def rotate_clip(data: bytes) -> bytes:
    """The same clip for a display that is mounted the other way up. Applied twice, it gives the original."""
    clip, updates = _parse(data)
    out = bytearray(data)
    table = np.frombuffer(data, _ENTRY, clip.frame_count + 1, _HEADER.size)
    for offset, (lines, pixels) in zip(table["offset"].tolist(), updates):
        records = np.zeros((len(lines), _LINE_BYTES), np.uint8)
        records[:, 0] = HEIGHT - lines[::-1]
        records[:, 1:17] = _REVERSED_BITS[pixels[::-1, ::-1]]
        out[offset + 1 : offset + 1 + records.size] = records.tobytes()
    struct.pack_into("<H", out, _FLAGS_OFFSET, 0 if clip.rotated else _ROTATED)
    struct.pack_into("<I", out, 12, zlib.crc32(out[_HEADER.size :]))
    return bytes(out)


def clip_stats(data: bytes) -> dict:
    """Size and activity. The averages cover the loop (entries L+1..N), not the lead-in."""
    clip = parse_clip(data)
    loop = clip.line_counts[clip.loop_start + 1 :]
    avg_lines = sum(loop) / len(loop)
    return {
        "size": clip.size,
        "max_size": MAX_SIZE,
        "frames": clip.frame_count,
        "fps": clip.fps,
        "duration_s": clip.frame_count / clip.fps,
        "avg_lines": avg_lines,
        "updates_per_s": sum(n > 0 for n in loop) / len(loop) * clip.fps,
        "lines_per_s": avg_lines * clip.fps,
    }
