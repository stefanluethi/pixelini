"""Writes clips to the board over its serial port, or with Simplicity Commander."""

import os
import struct
import subprocess
import tempfile
import time
import zlib
from pathlib import Path

import serial as pyserial
from serial.tools import list_ports

from pixelini import PixeliniError
from pixelini.clipformat import parse_clip, rotate_clip

CLIP_ADDRESS = 0x10000
TIMEOUT_S = 180

BAUD = 115200
BLOCK = 2048
MAX_SIZE_MASK, SEND_ROTATED = 0xFFFFFF, 1 << 31  # in the reply to a hello
REPLY = struct.Struct("<BBBBII")
PROTOCOL_VERSION = 1
JLINK_VENDOR_ID = 0x1366
STATUS = {1: "it refused the data", 2: "its memory could not be written", 3: "the clip arrived damaged"}


class DeviceError(PixeliniError):
    """The clip could not be written to the board."""


class NoAnswer(DeviceError):
    """No device replied, so nothing has been written."""


def _read_clip(path) -> bytes:
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        raise DeviceError(f"Cannot read {path}: {e.strerror}.") from None
    parse_clip(data)
    return data


def flash_clip(path, serial=None) -> None:
    """Validates the clip and writes it to the board, which then restarts.

    serial selects the board by its J-Link serial number if several are connected.
    """
    if serial is not None and not str(serial).isalnum():
        raise DeviceError(f"{serial} is not a valid serial number.")
    data = _read_clip(path)

    with tempfile.TemporaryDirectory(prefix="pixelini-") as folder:
        # Commander picks the file type by extension; .bin is written as it is.
        image = Path(folder, "clip.bin")
        image.write_bytes(data)
        command = ["commander", "flash", str(image), "--address", hex(CLIP_ADDRESS)]
        if serial is not None:
            command += ["--serialno", str(serial)]
        try:
            result = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors="replace", timeout=TIMEOUT_S,
                env=os.environ | {"QT_QPA_PLATFORM": "offscreen"},
                start_new_session=True,  # Ctrl+C must not interrupt a write
            )  # fmt: skip
        except FileNotFoundError:
            raise DeviceError("Simplicity Commander (commander) is not installed.") from None
        except subprocess.TimeoutExpired:
            raise DeviceError(f"Writing to the board did not finish within {TIMEOUT_S} s.") from None
    if result.returncode != 0:
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        reasons = [line for line in lines if "error" in line.lower()] or lines[-1:] or ["unknown error"]
        raise DeviceError(f"Writing to the board failed: {reasons[0]}")


def _request(link, kind: bytes, arg: int, payload: bytes = b"", tries: int = 5, wait: float = 0.4) -> int:
    """Sends one request, repeating it until a valid reply arrives. Returns the reply's value."""
    packet = struct.pack("<BcHI", 0xA5, kind, len(payload), arg) + payload
    packet += struct.pack("<I", zlib.crc32(packet))
    for _ in range(tries):
        link.reset_input_buffer()
        link.write(packet)
        link.flush()
        deadline = time.monotonic() + wait + len(packet) * 10 / BAUD
        received = b""
        while time.monotonic() < deadline:
            received += link.read(1)
            received = received[max(received.find(b"\x5a"), 0) :]  # skip noise before the start byte
            if len(received) < REPLY.size:
                continue
            _, reply_kind, status, version, value, crc = REPLY.unpack(received[: REPLY.size])
            if crc != zlib.crc32(received[: REPLY.size - 4]) or reply_kind != kind[0]:
                received = received[1:]
                continue
            if version != PROTOCOL_VERSION:
                raise DeviceError("The device's firmware does not match this version of the tool.")
            if status:
                raise DeviceError(f"The device reported a problem: {STATUS.get(status, f'error {status}')}.")
            if kind == b"D" and value != arg:
                received = received[REPLY.size :]  # late reply to an earlier block
                continue
            return value
    raise NoAnswer("The device does not answer.")


def _send(link, data: bytes, progress) -> None:
    link.write(b"\0")  # wakes the chip; it may miss this byte
    link.flush()
    time.sleep(0.02)
    # The chip listens for 0.4 s after waking, so several tries must fit into that.
    hello = _request(link, b"H", len(data), tries=20, wait=0.12)
    limit = hello & MAX_SIZE_MASK
    if len(data) > limit:
        raise DeviceError(f"The clip has {len(data)} bytes, but the device holds only {limit}.")
    if parse_clip(data).rotated != bool(hello & SEND_ROTATED):
        data = rotate_clip(data)  # the same size
    padded = data + b"\xff" * (-len(data) % 4)
    try:
        for offset in range(0, len(padded), BLOCK):
            _request(link, b"D", offset, padded[offset : offset + BLOCK])
            if progress:
                progress(min(offset + BLOCK, len(data)) / len(data))
        _request(link, b"E", 0)
    except NoAnswer:
        raise DeviceError("The connection to the device was lost. Please send the clip again.") from None


def find_ports() -> list[str]:
    """Serial ports that can belong to the starter kit."""
    return sorted(p.device for p in list_ports.comports() if p.vid == JLINK_VENDOR_ID)


def send_clip(path, port=None, progress=None) -> None:
    """Validates the clip and sends it over the serial port. The device then plays it.

    progress is called with the fraction done, 0 to 1. Raises NoAnswer if no device replied.
    """
    data = _read_clip(path)
    ports = [port] if port else find_ports()
    if not ports:
        raise NoAnswer("No board found. Is it connected?")
    problem = NoAnswer("The device does not answer.")
    for name in ports:
        try:
            with pyserial.Serial(name, BAUD, timeout=0.05, write_timeout=5, exclusive=True) as link:
                _send(link, data, progress)
                return
        except NoAnswer as e:
            problem = e
        except (pyserial.SerialException, OSError):
            problem = NoAnswer(f"The serial port {name} can't be used. Is another program using it?")
    raise problem


def write_clip(path, progress=None) -> None:
    """Sends the clip over the serial port, or uses Commander if the board does not answer."""
    try:
        send_clip(path, progress=progress)
    except NoAnswer:
        flash_clip(path)
