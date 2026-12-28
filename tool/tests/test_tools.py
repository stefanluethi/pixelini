"""power, source, device, preview and the command line. No board and no network is used."""

import subprocess

import numpy as np
import pytest

from pixelini import cli, device, source
from pixelini.clipformat import ClipError, encode_clip, parse_clip, render_clip
from pixelini.power import estimate, load_model


@pytest.fixture
def clip(tmp_path):
    frames = np.zeros((6, 128, 128), bool)
    for i in range(6):
        frames[i, 10 * i : 10 * i + 30, 20:90] = True
    path = tmp_path / "test.wtv"
    path.write_bytes(encode_clip(frames, 10))
    return path


def test_power():
    model = load_model()
    assert model["sleep_ua"] == 7.3 and model["measured"] is True and "STK3402" in model["note"]
    result = estimate({"updates_per_s": 10, "lines_per_s": 400}, model, 220)
    assert result["avg_ua"] == pytest.approx(7.3 + 10 * model["update_uc"] + 400 * model["line_uc"])
    assert result["days"] == pytest.approx(220000 / result["avg_ua"] / 24)


GOOD_URLS = ["https://www.youtube.com/watch?v=jNQXAC9IVRw", "http://youtu.be/jNQXAC9IVRw", "https://m.YouTube.com/shorts/x"]
BAD_URLS = [
    "", "youtube.com/watch?v=x", "file:///etc/passwd", "ftp://youtube.com/x", "https://example.com/youtube.com",
    "https://notyoutube.com/x", "https://youtube.com.example.org/x", "https://youtube.com@example.org/x",
    "https://example.org\\@youtube.com/x", "https://youtube.com:99999/x", "https://youtube.com/x y", "--exec=x",
    "https://youtube.com/\nx", "https://[youtube.com/x",
]  # fmt: skip


def fake_ytdlp(monkeypatch, output, returncode=0):
    calls = []

    class Process:
        def __init__(self, command, **options):
            calls.append((command, options))
            self.stdout = _Lines(output)
            self.returncode = returncode

        def wait(self):
            pass

        def kill(self):
            calls.append("killed")

    monkeypatch.setattr(source.subprocess, "Popen", Process)
    return calls


class _Lines(list):
    def close(self):
        pass


@pytest.mark.parametrize("url", GOOD_URLS)
def test_fetch(monkeypatch, tmp_path, url):
    video = tmp_path / "x.mp4"
    video.touch()
    calls = fake_ytdlp(monkeypatch, ["WT_PROGRESS  50.0%\n", "WT_PROGRESS N/A\n", f"WT_FILE {video}\n"])
    seen = []
    assert source.fetch(url, tmp_path, seen.append) == video
    assert seen == [0.5]
    command, options = calls[0]
    assert command[0] == "yt-dlp" and command[-2:] == ["--", url] and "--no-playlist" in command
    assert not options.get("shell")


@pytest.mark.parametrize("url", BAD_URLS)
def test_fetch_refuses_other_links(monkeypatch, tmp_path, url):
    calls = fake_ytdlp(monkeypatch, [])
    with pytest.raises(source.SourceError):
        source.fetch(url, tmp_path)
    assert not calls


def test_fetch_failure_and_cancel(monkeypatch, tmp_path):
    fake_ytdlp(monkeypatch, ["ERROR: [youtube] x: Video unavailable\n"], returncode=1)
    with pytest.raises(source.SourceError, match="Video unavailable"):
        source.fetch(GOOD_URLS[0], tmp_path)
    calls = fake_ytdlp(monkeypatch, ["WT_PROGRESS 1%\n"])

    def cancel(_):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        source.fetch(GOOD_URLS[0], tmp_path, cancel)
    assert calls[-1] == "killed"


def fake_commander(monkeypatch, returncode=0, output="DONE"):
    calls = []

    def run(command, **options):
        with open(command[2], "rb") as file:
            calls.append((command, options, file.read()))
        return subprocess.CompletedProcess(command, returncode, output)

    monkeypatch.setattr(device.subprocess, "run", run)
    return calls


def test_flash(monkeypatch, clip):
    calls = fake_commander(monkeypatch)
    device.flash_clip(clip, serial="440012345")
    command, options, written = calls[0]
    assert command[:2] == ["commander", "flash"] and command[2].endswith(".bin")
    assert command[3:] == ["--address", "0x10000", "--serialno", "440012345"]
    assert written == clip.read_bytes()
    assert options["env"]["QT_QPA_PLATFORM"] == "offscreen" and not options.get("shell")


def test_flash_refuses_bad_input(monkeypatch, clip):
    calls = fake_commander(monkeypatch)
    with pytest.raises(device.DeviceError):
        device.flash_clip(clip, serial="--masserase")
    with pytest.raises(device.DeviceError):
        device.flash_clip(clip.with_name("missing.wtv"))
    clip.write_bytes(clip.read_bytes()[:-2])
    with pytest.raises(ClipError):
        device.flash_clip(clip)
    assert not calls


def test_flash_failure(monkeypatch, clip, capsys):
    fake_commander(monkeypatch, 1, "Connecting...\nERROR: Could not open J-Link connection.\nDONE\n")
    assert cli.main(["flash", str(clip)]) == 1
    assert capsys.readouterr().err == (
        "pixelini: Writing to the board failed: ERROR: Could not open J-Link connection.\n"
    )


def test_cli_convert_info_preview(videos, tmp_path, capsys):
    out = tmp_path / "out.wtv"
    assert cli.main(["convert", str(videos["testsrc2"]), "-o", str(out), "--duration", "1", "--fps", "8", "--invert"]) == 0
    assert parse_clip(out.read_bytes()).frame_count == 8
    capsys.readouterr()
    assert cli.main(["info", str(out)]) == 0
    text = capsys.readouterr().out
    assert "CR2032" in text and "CR2016" in text
    for kind in ("gif", "mp4", "png"):
        target = tmp_path / f"preview.{kind}"
        assert cli.main(["preview", str(out), "-o", str(target)]) == 0
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", target, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            capture_output=True, check=True,
        ).stdout  # fmt: skip
        if kind != "png":
            shown = np.frombuffer(raw, np.uint8).reshape(-1, 512, 512)[:, 2::4, 2::4] > 127
            assert np.array_equal(shown, render_clip(out.read_bytes())[:-1])


def test_cli_errors(tmp_path, capsys):
    junk = tmp_path / "junk.wtv"
    junk.write_bytes(b"junk")
    out = str(tmp_path / "out.wtv")
    for arguments in (
        ["info", str(junk)],
        ["info", str(tmp_path / "missing.wtv")],
        ["convert", str(junk), "-o", out],
        ["convert", "https://example.com/x", "-o", out],
        ["convert", str(junk), "-o", out, "--fps", "99"],
        ["preview", str(junk), "-o", str(tmp_path / "x.avi")],
    ):
        assert cli.main(arguments) == 1
        error = capsys.readouterr().err
        assert error.startswith("pixelini: ") and error.count("\n") == 1
