"""Sends clips to a simulated device on a pseudo terminal, written from docs/interfaces.md."""

import os
import shutil
import struct
import subprocess
import threading
import tty
import zlib
from pathlib import Path

import numpy as np
import pytest

from pixelini import device
from pixelini.clipformat import encode_clip, parse_clip, render_clip, rotate_clip


class FakeDevice:
    def __init__(self, faults=(), status=0, limit=0xF0000, rotated=False):
        self.master, self.slave = os.openpty()
        tty.setraw(self.master)
        tty.setraw(self.slave)
        self.port = os.ttyname(self.slave)
        self.faults, self.status, self.limit = list(faults), status, limit | rotated << 31
        self.flash, self.requests = {}, []
        threading.Thread(target=self.run, daemon=True).start()

    def read(self, n):
        data = b""
        while len(data) < n:
            data += os.read(self.master, n - len(data))
        return data

    def run(self):
        try:
            while True:
                if self.read(1) != b"\xa5":
                    continue
                head = b"\xa5" + self.read(7)
                _, kind, length, arg = struct.unpack("<BcHI", head)
                payload = self.read(length)
                assert self.read(4) == struct.pack("<I", zlib.crc32(head + payload))
                self.requests.append((kind, arg))
                fault = self.faults.pop(0) if self.faults else None
                if fault == "lost request":
                    continue
                if kind == b"D":
                    assert arg % 2048 == 0 and length % 4 == 0 and 0 < length <= 2048
                    self.flash[arg] = payload
                status = self.status if kind == b"E" else 0
                reply = struct.pack("<BcBBI", 0x5A, kind, status, 1, self.limit if kind == b"H" else arg)
                reply += struct.pack("<I", zlib.crc32(reply))
                if fault == "damaged reply":
                    reply = reply[:5] + b"\x5a" + reply[6:]
                if fault == "noise":
                    reply = b"\x00\x5a\x13" + reply
                if fault != "lost reply":
                    os.write(self.master, reply)
        except OSError:
            pass

    def content(self):
        return b"".join(self.flash[k] for k in sorted(self.flash))


@pytest.fixture
def clip(tmp_path):
    frames = np.random.default_rng(1).random((4, 128, 128)) > 0.5
    path = tmp_path / "clip.wtv"
    path.write_bytes(encode_clip(frames, 10))
    return path


@pytest.mark.parametrize("fault", [None, "lost request", "lost reply", "damaged reply", "noise"])
def test_send(clip, fault):
    fake, seen = FakeDevice([None, fault, None, fault]), []
    device.send_clip(clip, fake.port, seen.append)
    data = clip.read_bytes()
    assert fake.content()[: len(data)] == data and set(fake.content()[len(data) :]) <= {0xFF}
    assert seen == sorted(seen) and seen[-1] == 1
    assert fake.requests[0] == (b"H", len(data)) and fake.requests[-1][0] == b"E"


@pytest.mark.parametrize("stored_rotated", [False, True])
@pytest.mark.parametrize("wants_rotated", [False, True])
def test_send_rotates_if_needed(clip, stored_rotated, wants_rotated):
    original = clip.read_bytes()
    if stored_rotated:
        clip.write_bytes(rotate_clip(original))
    fake = FakeDevice(rotated=wants_rotated, limit=0x3A000)
    device.send_clip(clip, fake.port)
    received = fake.content()[: len(original)]
    assert received == (rotate_clip(original) if wants_rotated else original)
    assert parse_clip(received).rotated == wants_rotated
    assert np.array_equal(render_clip(received), render_clip(original))


def test_send_respects_the_limit_of_a_rotated_device(clip):
    with pytest.raises(device.DeviceError, match="holds only 5000"):
        device.send_clip(clip, FakeDevice(limit=5000, rotated=True).port)


def test_send_reports_problems(clip, monkeypatch):
    with pytest.raises(device.DeviceError, match="damaged"):
        device.send_clip(clip, FakeDevice(status=3).port)
    with pytest.raises(device.DeviceError, match="holds only 5000"):
        device.send_clip(clip, FakeDevice(limit=5000).port)
    with pytest.raises(device.DeviceError, match="lost") as error:
        device.send_clip(clip, FakeDevice([None, None] + ["lost request"] * 9).port)
    assert not isinstance(error.value, device.NoAnswer)
    monkeypatch.setattr(device, "find_ports", list)
    with pytest.raises(device.NoAnswer, match="No board"):
        device.send_clip(clip)


def test_write_falls_back_only_if_nothing_was_sent(clip, monkeypatch):
    flashed = []
    monkeypatch.setattr(device, "flash_clip", flashed.append)
    for error, expected in ((device.NoAnswer("x"), [clip]), (device.DeviceError("x"), [])):
        flashed.clear()

        def send(*args, error=error, **options):
            raise error

        monkeypatch.setattr(device, "send_clip", send)
        if expected:
            device.write_clip(clip)
        else:
            with pytest.raises(device.DeviceError):
                device.write_clip(clip)
        assert flashed == expected


FIRMWARE_TESTS = Path(__file__).parents[2] / "firmware" / "test"


@pytest.mark.parametrize("board, wearable", [("stk", False), ("wearable", True)])
def test_send_to_the_real_loader(clip, tmp_path, board, wearable):
    """The firmware's own loader, compiled for the PC, at the other end of the line."""
    compiler = shutil.which("cc")
    if not compiler:
        pytest.skip("no C compiler")
    source = FIRMWARE_TESTS.parent / "src"
    program = tmp_path / "loader"
    subprocess.run(
        [compiler, "-std=c11", "-D_GNU_SOURCE", f"-DSIM_WEARABLE={int(wearable)}", f"-I{FIRMWARE_TESTS / 'sim'}",
         f"-I{source}", "-o", program, FIRMWARE_TESTS / "sim/loader_pty.c", FIRMWARE_TESTS / "sim/chip.c",
         *(source / name for name in ("loader.c", "clip.c", "frame.c", "flashplan.c"))],
        check=True,
    )  # fmt: skip
    master, slave = os.openpty()
    other, port = os.openpty()
    for fd in (master, slave, other, port):
        tty.setraw(fd)

    def connect(source_fd, target_fd):
        try:
            while data := os.read(source_fd, 4096):
                os.write(target_fd, data)
        except OSError:
            pass

    for fds in ((master, other), (other, master)):
        threading.Thread(target=connect, args=fds, daemon=True).start()
    memory = tmp_path / "flash"
    process = subprocess.Popen([program, os.ttyname(slave), memory])
    try:
        device.send_clip(clip, os.ttyname(port))
        assert process.wait(10) == 0
    finally:
        process.kill()
    original = clip.read_bytes()
    assert memory.read_bytes()[: len(original)] == (rotate_clip(original) if wearable else original)
