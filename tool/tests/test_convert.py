import time
from dataclasses import replace

import numpy as np
import pytest
from conftest import ffmpeg

from pixelini.clipformat import MAX_SIZE, clip_stats, parse_clip, render_clip
from pixelini.convert import DITHERS, ConvertError, ConvertSettings, convert, load_gray, probe, read_frames, to_mono

GRADIENT = np.broadcast_to(np.linspace(0, 255, 128).astype(np.uint8), (2, 128, 128))


@pytest.mark.parametrize("name", ["testsrc2", "mandelbrot"])
def test_convert_video(videos, name):
    settings = ConvertSettings(fps=10, start=1, duration=2, loop_start_s=0.5)
    data = convert(videos[name], settings)
    clip = parse_clip(data)
    assert (clip.frame_count, clip.loop_start) == (20, 5)
    screens = render_clip(data)
    assert np.array_equal(screens[:20], to_mono(load_gray(videos[name], settings), settings))
    assert 0.1 < screens.mean() < 0.9
    lines = [clip_stats(convert(videos[name], replace(settings, skip_threshold=t)))["avg_lines"] for t in (0, 4, 8)]
    assert lines[0] >= lines[1] >= lines[2]


def test_probe(videos):
    info = probe(videos["testsrc2"])
    assert (info["width"], info["height"], info["fps"]) == (320, 240, 25)
    assert info["duration"] == pytest.approx(4, abs=0.1)


@pytest.mark.parametrize("dither", DITHERS)
@pytest.mark.parametrize("level", [0, 64, 128, 191, 255])
def test_dithering_keeps_brightness(dither, level):
    mono = to_mono(np.full((2, 128, 128), level, np.uint8), ConvertSettings(dither=dither))
    expected = float(level >= 128) if dither == "threshold" else level / 255
    assert mono.mean() == pytest.approx(expected, abs=0.02)
    if level in (0, 255):
        assert mono.all() == mono.any() == bool(level)


@pytest.mark.parametrize("dither", ["bayer4", "bayer8", "floyd"])
def test_dithering_follows_gradient(dither):
    mono = to_mono(GRADIENT, ConvertSettings(dither=dither))
    columns = mono[0].reshape(128, 8, 16).mean(axis=(0, 2))
    assert np.allclose(columns, (np.arange(8) + 0.5) / 8, atol=0.04)


def test_bayer_matrix_is_the_standard_one():
    from pixelini.convert import _bayer

    expected = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
    assert np.allclose(_bayer(4)[:4, :4] * 16 - 0.5, expected)
    assert sorted(_bayer(8)[:8, :8].ravel() * 64 - 0.5) == pytest.approx(list(range(64)))


def test_adjustments():
    from pixelini.convert import _adjust

    neutral = _adjust(GRADIENT, ConvertSettings())
    assert np.array_equal(np.rint(neutral * 255), GRADIENT)
    adjust = lambda **changes: _adjust(GRADIENT, ConvertSettings(**changes))
    assert (adjust(brightness=0.2)[..., :100] > neutral[..., :100]).all()
    assert (adjust(gamma=2)[..., 1:-1] > neutral[..., 1:-1]).all()
    assert np.allclose(adjust(invert=True), 1 - neutral)
    assert np.allclose(adjust(contrast=0), 0.5)
    edge = np.zeros((1, 128, 128), np.uint8)
    edge[..., 64:] = 200
    edge[..., :64] = 50
    sharp = _adjust(edge, ConvertSettings(sharpness=1)) * 255
    assert np.allclose(sharp[0, 64, [0, 63, 64, 127]], [50, 12.5, 237.5, 200])


def test_floyd_is_fast_enough_for_300_frames():
    gray = np.random.default_rng(0).integers(0, 256, (300, 128, 128), dtype=np.uint8)
    began = time.perf_counter()
    to_mono(gray, ConvertSettings(dither="floyd"))
    assert time.perf_counter() - began < 5


# A white disc in the middle and a white square in the top left corner, on black.
def marked_video(path, width, height, *options):
    disc = f"lt(hypot((X+0.5-{width}/2),(Y+0.5-{height}/2)),{min(width, height)}/4)"
    corner = f"lt(X,{width}/8)*lt(Y,{height}/8)"
    ffmpeg("-f", "lavfi", "-i", f"color=black:size={width}x{height}:rate=10,format=gray,geq=lum='255*max({disc},{corner})'",
           "-t", 0.5, "-pix_fmt", "yuv420p", *options, path)  # fmt: skip
    return path


def assert_disc(gray):
    """The disc is centred, round and half the picture wide, and black and white use the full range."""
    ys, xs = np.nonzero(gray[0, 20:108, 20:108] > 127)
    for values in (ys, xs):
        assert values.mean() + 20 == pytest.approx(63.5, abs=1)
        assert np.ptp(values) + 1 == pytest.approx(64, abs=2)
    assert gray[0, 64, 64] >= 250 and gray[0, 64, 20] <= 5


@pytest.mark.parametrize("size", [(640, 360), (202, 358), (1000, 100), (128, 128), (64, 48)])
def test_square_crop_of_any_shape(tmp_path, size):
    assert_disc(load_gray(marked_video(tmp_path / "v.mp4", *size), ConvertSettings(duration=0.2)))


def test_non_square_pixels(tmp_path):
    # 360x240 pixels shown as 180x240. The ellipse in the file is a disc of 90 on screen.
    path = tmp_path / "v.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=black:size=360x240:rate=10,format=gray,geq=lum='255*lt(hypot((X+0.5-180)/2,Y+0.5-120),45)',setsar=1/2",
           "-t", 0.5, "-pix_fmt", "yuv420p", path)  # fmt: skip
    info = probe(path)
    assert (info["width"], info["height"]) == (180, 240)
    assert_disc(load_gray(path, ConvertSettings(duration=0.2)))


def test_rotation_metadata(tmp_path):
    upright = marked_video(tmp_path / "v.mp4", 320, 320)
    turned = tmp_path / "turned.mp4"
    ffmpeg("-display_rotation", 90, "-i", upright, "-c", "copy", turned)
    wide = tmp_path / "wide.mp4"
    ffmpeg("-display_rotation", 90, "-i", marked_video(tmp_path / "w.mp4", 320, 180), "-c", "copy", wide)
    settings = ConvertSettings(duration=0.2)
    corners = lambda g: [bool(g[0, y, x] > 127) for y, x in ((5, 5), (5, 122), (122, 5), (122, 122))]
    assert corners(load_gray(upright, settings)) == [True, False, False, False]
    assert corners(load_gray(turned, settings)) == [False, False, True, False]  # counter-clockwise
    info = probe(wide)
    assert (info["width"], info["height"]) == (180, 320)
    assert_disc(load_gray(wide, settings))


def test_crop_position(tmp_path):
    path = tmp_path / "v.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=black:size=400x200:rate=10,format=gray,geq=lum='255*gte(X,300)'",
           "-t", 0.5, "-pix_fmt", "yuv420p", path)  # fmt: skip
    white = lambda **crop: (load_gray(path, ConvertSettings(duration=0.1, **crop))[0] > 127).mean()
    assert white(crop_x=0) == white(crop_x=0.5) == 0
    assert white(crop_x=1) == pytest.approx(0.5, abs=0.02)
    assert white(crop_x=0.75, crop_zoom=4) == pytest.approx(0.5, abs=0.03)
    assert white(crop_x=1, crop_zoom=4) == 1


def test_video_shorter_than_requested(videos):
    settings = ConvertSettings(start=3, duration=10)
    assert 9 <= len(load_gray(videos["testsrc2"], settings)) <= 11
    with pytest.raises(ConvertError, match="after the end"):
        convert(videos["testsrc2"], replace(settings, loop_start_s=5))
    with pytest.raises(ConvertError, match="no picture"):
        load_gray(videos["testsrc2"], replace(settings, start=60))


def test_errors_are_one_sentence(tmp_path, videos):
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video")
    for action in (
        lambda: load_gray(junk, ConvertSettings()),
        lambda: probe(junk),
        lambda: probe(tmp_path / "missing.mp4"),
        lambda: load_gray(videos["testsrc2"], ConvertSettings(fps=31)),
        lambda: load_gray(videos["testsrc2"], ConvertSettings(crop_zoom=0.5)),
        lambda: to_mono(GRADIENT, ConvertSettings(dither="magic")),
        lambda: to_mono(GRADIENT, ConvertSettings(gamma=float("nan"))),
    ):
        with pytest.raises(ConvertError) as error:
            action()
        assert "\n" not in str(error.value)


def test_still_image(tmp_path, videos):
    image = tmp_path / "still.png"
    ffmpeg("-i", videos["testsrc2"], "-frames:v", 1, image)
    assert parse_clip(convert(image, ConvertSettings())).line_counts == [128, 0]


def test_result_fits_the_device(videos):
    assert len(convert(videos["mandelbrot"], ConvertSettings(fps=30, duration=4))) < MAX_SIZE


def test_read_frames_shows_the_same_as_the_command_line(videos):
    path = videos["mandelbrot"]  # 320x240
    settings = ConvertSettings(start=1.0, duration=1.0, crop_zoom=1.5)
    raw = read_frames(path, start=1.0, rate=10, count=10, x=80, y=40, w=160, h=160, out_w=128, out_h=128)
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 128, 128)
    assert np.array_equal(frames, load_gray(path, settings))
