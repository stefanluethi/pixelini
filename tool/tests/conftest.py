import subprocess

import pytest


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


@pytest.fixture(scope="session")
def videos(tmp_path_factory):
    """Generated test videos by name."""
    folder = tmp_path_factory.mktemp("videos")
    for name in ("testsrc2", "mandelbrot"):
        ffmpeg("-f", "lavfi", "-i", f"{name}=size=320x240:rate=25", "-t", 4, "-pix_fmt", "yuv420p", folder / f"{name}.mp4")
    return {name: folder / f"{name}.mp4" for name in ("testsrc2", "mandelbrot")}
