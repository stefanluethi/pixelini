"""Writes clips to the board with Simplicity Commander."""

import os
import subprocess
import tempfile
from pathlib import Path

from weartube import WeartubeError
from weartube.clipformat import parse_clip

CLIP_ADDRESS = 0x10000
TIMEOUT_S = 180


class DeviceError(WeartubeError):
    """The clip could not be written to the board."""


def flash_clip(path, serial=None) -> None:
    """Validates the clip and writes it to the board, which then restarts.

    serial selects the board by its J-Link serial number if several are connected.
    """
    if serial is not None and not str(serial).isalnum():
        raise DeviceError(f"{serial} is not a valid serial number.")
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        raise DeviceError(f"Cannot read {path}: {e.strerror}.") from None
    parse_clip(data)

    with tempfile.TemporaryDirectory(prefix="weartube-") as folder:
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
