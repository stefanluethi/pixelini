import re
import struct
import time
import zlib

import numpy as np
import pytest

from weartube import clipformat
from weartube.clipformat import (
    MAX_SIZE,
    ClipError,
    clip_stats,
    encode_clip,
    parse_clip,
    render_clip,
    rotate_clip,
)


def decode(data, flags=0):
    """Independent plain-Python decoder, written from docs/interfaces.md only.

    Returns (loop start, [screen after each entry]), a screen being 128 rows of 128 bools.
    """
    assert data[0:4] == b"WTUB"
    u16 = lambda at: data[at] | data[at + 1] << 8
    u32 = lambda at: u16(at) | u16(at + 2) << 16
    assert (u16(4), u16(6), u32(8), u32(12)) == (1, 32, len(data), zlib.crc32(data[32:]))
    assert (u16(16), u16(18), u16(26), u32(28)) == (128, 128, flags, 32)
    screen = [[None] * 128 for _ in range(128)]
    screens = []
    for i in range(u16(20) + 1):
        offset, count = u32(32 + 8 * i), u16(36 + 8 * i)
        assert u16(38 + 8 * i) == 0
        if count == 0:
            assert offset == 0
        else:
            assert offset % 2 == 0 and data[offset] == 0x01
            at, last = offset + 1, 0
            for _ in range(count):
                address = data[at]
                assert last < address <= 128
                last = address
                for x in range(128):
                    screen[address - 1][x] = bool(data[at + 1 + x // 8] >> (x % 8) & 1)
                assert data[at + 17] == 0
                at += 18
            assert data[at] == 0
        screens.append([row[:] for row in screen])
    return u16(24), screens


def noisy_frames(count, seed=1, flips=300):
    """A random picture in which a few random pixels change every frame, and one band moves."""
    rng = np.random.default_rng(seed)
    frames = np.empty((count, 128, 128), bool)
    frames[0] = rng.random((128, 128)) < 0.5
    for i in range(1, count):
        frames[i] = frames[i - 1]
        frames[i].reshape(-1)[rng.integers(0, 128 * 128, flips)] ^= True
        frames[i, 40:50] = np.roll(frames[i, 40:50], 3, axis=1)
    return frames


@pytest.mark.parametrize("loop_start", [0, 5, 11])
@pytest.mark.parametrize("threshold", [0, 4])
def test_round_trip_and_loop(loop_start, threshold):
    frames = noisy_frames(12)
    data = encode_clip(frames, 10, loop_start, threshold)
    decoded_loop, screens = decode(data)
    screens = np.array(screens, bool)
    assert decoded_loop == loop_start
    assert np.array_equal(render_clip(data), screens)
    assert np.array_equal(screens[12], screens[loop_start])
    assert np.array_equal(screens[loop_start], frames[loop_start])
    wrong = (screens[:12] != frames).sum(axis=2)
    assert wrong.max() <= threshold
    if threshold:
        assert wrong.max() > 0
        assert len(data) < len(encode_clip(frames, 10, loop_start))


@pytest.mark.parametrize("threshold", [0, 4])
def test_rotated_clip(threshold):
    """On a display mounted upside down, a rotated clip shows the same as the original on an upright one."""
    data = encode_clip(noisy_frames(12), 10, 5, threshold)
    rotated = rotate_clip(data)
    assert len(rotated) == len(data) and rotated != data
    assert rotate_clip(rotated) == data
    screens, turned = decode(data)[1], decode(rotated, flags=1)[1]
    for screen, other in zip(screens, turned, strict=True):
        assert [row[::-1] for row in other[::-1]] == screen
    before, after = parse_clip(data), parse_clip(rotated)
    assert (before.rotated, after.rotated) == (False, True)
    assert after.line_counts == before.line_counts
    assert np.array_equal(render_clip(rotated), render_clip(data))
    assert clip_stats(rotated) == clip_stats(data)


def test_pixel_order():
    frame = np.zeros((1, 128, 128), bool)
    frame[0, 0, 0] = frame[0, 0, 9] = frame[0, 127, 127] = True
    data = encode_clip(frame, 10)
    assert struct.unpack_from("<IH", data, 32) == (48, 128)
    assert data[48:52] == bytes([1, 1, 0x01, 0x02])
    assert data[-19:] == bytes([128, *[0] * 15, 0x80, 0, 0])


def test_stale_lines_are_refreshed_after_one_second():
    frames = np.zeros((40, 128, 128), bool)
    frames[3:, 7, 20] = True  # stays below the threshold for good
    screens = render_clip(encode_clip(frames, 10, skip_threshold=2))
    wrong = (screens[:40] != frames).any(axis=(1, 2))
    assert wrong.tolist() == [3 <= i < 13 for i in range(40)]


def test_loop_shorter_than_the_refresh_time_starts_exact():
    frames = np.zeros((8, 128, 128), bool)
    frames[2:, 7, 20] = True
    screens = render_clip(encode_clip(frames, 10, loop_start=4, skip_threshold=2))
    assert np.array_equal(screens[4:8], frames[4:8])
    assert np.array_equal(screens[8], frames[4])


def test_single_and_static_frames():
    frames = noisy_frames(1)
    clip = parse_clip(encode_clip(frames, 1))
    assert (clip.frame_count, clip.fps, clip.line_counts) == (1, 1.0, [128, 0])
    data = encode_clip(np.repeat(frames, 5, axis=0), 10)
    assert parse_clip(data).line_counts == [128, 0, 0, 0, 0, 0]
    assert clip_stats(data)["lines_per_s"] == 0


def test_stats_cover_the_loop_only():
    frames = np.zeros((5, 128, 128), bool)
    frames[1] = True  # 128 lines in entries 1 and 2, before the loop
    frames[4, :10] = True  # 10 lines in entries 4 and 5, inside the loop
    data = encode_clip(frames, 16, loop_start=2)
    stats = clip_stats(data)
    assert parse_clip(data).line_counts == [128, 128, 128, 0, 10, 10]
    assert stats["avg_lines"] == pytest.approx(20 / 3)
    assert stats["updates_per_s"] == pytest.approx(16 * 2 / 3)
    assert stats["lines_per_s"] == pytest.approx(16 * 20 / 3)
    assert (stats["frames"], stats["duration_s"], stats["size"]) == (5, 5 / 16, len(data))


@pytest.mark.parametrize("fps, period", [(1, 32768), (12, 2731), (30, 1092), (60, 546)])
def test_frame_period(fps, period):
    data = encode_clip(noisy_frames(2), fps)
    assert struct.unpack_from("<H", data, 22) == (period,)
    assert parse_clip(data).fps == 32768 / period


@pytest.mark.parametrize("loop_start", [0, 420])
def test_too_large_error_gives_working_advice(loop_start):
    frames = np.random.default_rng(3).random((450, 128, 128)) < 0.5
    began = time.perf_counter()
    with pytest.raises(ClipError) as error:
        encode_clip(frames, 15, loop_start)
    assert time.perf_counter() - began < 5
    message = str(error.value)
    too_much, seconds, fps = re.search(r"is (\d+) bytes .*shorten it to ([\d.]+) s .* to (\d+) fps", message).groups()
    assert int(too_much) == 32 + 451 * 8 + 451 * 2306 - MAX_SIZE
    assert 27 < float(seconds) < 30
    short = frames[: int(float(seconds) * 15)]
    encode_clip(short, 15, min(loop_start, len(short) - 1))
    fewer = frames[(np.arange(30 * int(fps)) * 15 / int(fps)).astype(int)]
    encode_clip(fewer, int(fps))


@pytest.mark.parametrize(
    "arguments",
    [
        dict(frames=np.zeros((0, 128, 128), bool), fps=10),
        dict(frames=np.zeros((2, 64, 128), bool), fps=10),
        dict(frames=np.zeros((2, 128, 128), bool), fps=0),
        dict(frames=np.zeros((2, 128, 128), bool), fps=float("nan")),
        dict(frames=np.zeros((2, 128, 128), bool), fps=0.1),
        dict(frames=np.zeros((2, 128, 128), bool), fps=10, loop_start=2),
        dict(frames=np.zeros((2, 128, 128), bool), fps=10, skip_threshold=-1),
    ],
)
def test_encoder_rejects_bad_input(arguments):
    with pytest.raises(ClipError):
        encode_clip(**arguments)


def patched(data, offset, new, fix_crc=True):
    data = bytearray(data)
    data[offset : offset + len(new)] = new
    if fix_crc:
        data[12:16] = struct.pack("<I", zlib.crc32(data[32:]))
    return bytes(data)


def test_parser_rejects_damage():
    frames = np.zeros((4, 128, 128), bool)
    frames[1, 3:6] = True
    good = encode_clip(frames, 10)
    parse_clip(good)
    entry = lambda i: 32 + 8 * i
    offset_1 = struct.unpack_from("<I", good, entry(1))[0]
    u16, u32 = (lambda v: struct.pack("<H", v)), (lambda v: struct.pack("<I", v))
    damaged = {
        "empty": b"",
        "short": good[:20],
        "cut": good[:-1],
        "longer": good + b"\0",
        "checksum": patched(good, offset_1 + 5, b"\x55", fix_crc=False),
        "magic": patched(good, 0, b"X"),
        "version": patched(good, 4, u16(2)),
        "header size": patched(good, 6, u16(40)),
        "width": patched(good, 16, u16(64)),
        "no frames": patched(good, 20, u16(0)),
        "too many frames": patched(good, 20, u16(60000)),
        "period": patched(good, 22, u16(100)),
        "loop start": patched(good, 24, u16(4)),
        "reserved": patched(good, 26, u16(2)),
        "table offset": patched(good, 28, u32(34)),
        "first frame": patched(good, entry(0) + 4, u16(127)),
        "129 lines": patched(good, entry(1) + 4, u16(129)),
        "entry reserved": patched(good, entry(1) + 6, u16(1)),
        "odd offset": patched(good, entry(1), u32(offset_1 + 1)),
        "offset in table": patched(good, entry(1), u32(32)),
        "offset outside": patched(good, entry(1), u32(len(good) - 10)),
        "huge offset": patched(good, entry(1), u32(0xFFFFFFFE)),
        "offset without lines": patched(good, entry(3), u32(offset_1)),
        "mode byte": patched(good, offset_1, b"\0"),
        "address 0": patched(good, offset_1 + 1, b"\0"),
        "address order": patched(good, offset_1 + 1, b"\x05"),
        "address 129": patched(good, offset_1 + 1 + 36, b"\x81"),
        "line end": patched(good, offset_1 + 18, b"\1"),
        "loop": patched(good, offset_1 + 1, b"\x01"),
    }
    for name, data in damaged.items():
        for function in (parse_clip, render_clip):
            with pytest.raises(ClipError):
                function(data)
                pytest.fail(f"accepted: {name}")


def test_flipped_header_and_table_bytes_are_rejected():
    good = encode_clip(noisy_frames(2), 10)
    fields = [i for i in range(48) if i not in (22, 23, 24)]  # header and table; period and loop start stay plausible
    for i in fields:
        with pytest.raises(ClipError):
            parse_clip(patched(good, i, bytes([good[i] ^ 0x80]), fix_crc=False))


def test_display_update_is_contract_size():
    frames = np.zeros((2, 128, 128), bool)
    frames[1, 10] = True
    data = encode_clip(frames, 10)
    assert len(data) == 32 + 3 * 8 + 2306 + 20 + 20
    assert clipformat.MAX_SIZE == 983040
