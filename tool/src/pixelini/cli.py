"""Command line interface."""

import argparse
import sys
import tempfile
from dataclasses import fields
from pathlib import Path

from pixelini import PixeliniError
from pixelini.clipformat import clip_stats, parse_clip
from pixelini.convert import DITHERS, ConvertSettings, convert
from pixelini.device import flash_clip, send_clip
from pixelini.power import estimate, load_model
from pixelini.preview import write_preview
from pixelini.source import fetch, is_url

BATTERIES = {"CR2032": 220, "CR2016": 90}  # mAh

_SETTING_HELP = {
    "fps": "frames per second, 1 to 30",
    "start": "start in the video, in seconds",
    "duration": "length of the clip in seconds",
    "crop_zoom": "1 = largest square that fits, 2 = half of that, ...",
    "crop_x": "centre of the crop, 0 (left) to 1 (right)",
    "crop_y": "centre of the crop, 0 (top) to 1 (bottom)",
    "brightness": "-1 to 1",
    "contrast": "factor around mid grey",
    "gamma": "above 1 brightens the mid tones",
    "sharpness": "0 = off, 1 = strong",
    "invert": "swap black and white",
    "dither": "how grey becomes black and white",
    "loop_start_s": "where the clip restarts after its end, in seconds from its start",
    "skip_threshold": "changed pixels per line that may be ignored; saves size and battery",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pixelini", description="Makes and loads clips for the Pixelini wearable.")
    commands = parser.add_subparsers(dest="command", required=True)
    defaults = argparse.ArgumentDefaultsHelpFormatter

    p = commands.add_parser("convert", help="convert a video to a clip", formatter_class=defaults)
    p.add_argument("input", help="video file or YouTube link")
    p.add_argument("-o", "--output", required=True, help="clip file to write (.wtv)")
    for field in fields(ConvertSettings):
        flag = "--" + field.name.replace("_", "-")
        options = {"default": field.default, "help": _SETTING_HELP[field.name]}
        if field.type is bool:
            options["action"] = "store_true"
        else:
            options["type"] = field.type
        if field.name == "dither":
            options["choices"] = DITHERS
        p.add_argument(flag, **options)

    p = commands.add_parser("info", help="show size, activity and battery estimate of a clip")
    p.add_argument("clip")

    p = commands.add_parser("preview", help="write a clip as .gif, .mp4 or .png (contact sheet)")
    p.add_argument("clip")
    p.add_argument("-o", "--output", required=True, help="file ending in .gif, .mp4 or .png")

    p = commands.add_parser("flash", help="write a clip to the connected board")
    p.add_argument("clip")
    p.add_argument("--serial", help="J-Link serial number, if several boards are connected")

    p = commands.add_parser("send", help="send a clip over the serial port, without the debugger")
    p.add_argument("clip")
    p.add_argument("--port", help="serial port; found automatically by default")

    p = commands.add_parser("ui", help="open the tool in the browser", formatter_class=defaults)
    p.add_argument("--port", type=int, default=8128, help="local port")
    p.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    return parser


def _print_info(data: bytes) -> None:
    stats, model = clip_stats(data), load_model()
    print(f"Size      {stats['size']} bytes, {100 * stats['size'] / stats['max_size']:.1f} % of the device's space")
    print(f"Length    {stats['duration_s']:.1f} s, {stats['frames']} frames at {stats['fps']:.2f} fps")
    print(f"Loop      starts at frame {parse_clip(data).loop_start}")
    print(f"Activity  {stats['avg_lines']:.1f} of 128 lines per frame, {stats['updates_per_s']:.1f} updates per second")
    for name, capacity in BATTERIES.items():
        result = estimate(stats, model, capacity)
        print(f"{name}    {result['days']:.1f} days at {result['avg_ua']:.1f} uA ({capacity} mAh)")
    if not model["measured"]:
        print(f"The battery estimate is rough: {model['note']}")


def _convert(args) -> None:
    settings = ConvertSettings(**{f.name: getattr(args, f.name) for f in fields(ConvertSettings)})
    settings.validate()
    if is_url(args.input):
        with tempfile.TemporaryDirectory(prefix="pixelini-") as folder:

            def show(fraction):
                print(f"\rDownloading {100 * fraction:3.0f} %", end="", file=sys.stderr, flush=True)

            try:
                video = fetch(args.input, folder, show if sys.stderr.isatty() else None)
            finally:
                if sys.stderr.isatty():
                    print(file=sys.stderr)
            data = convert(video, settings)
    else:
        data = convert(args.input, settings)
    Path(args.output).write_bytes(data)
    print(f"Wrote {args.output}")
    _print_info(data)


def _ui(args) -> None:
    try:
        from pixelini import webui
    except ImportError as e:
        raise PixeliniError(f"The browser UI cannot be loaded: {e}.") from None
    webui.main(args.port, not args.no_browser)


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "convert":
            _convert(args)
        elif args.command == "info":
            _print_info(Path(args.clip).read_bytes())
        elif args.command == "preview":
            write_preview(Path(args.clip).read_bytes(), args.output)
            print(f"Wrote {args.output}")
        elif args.command == "flash":
            flash_clip(args.clip, args.serial)
            print("The clip is on the board.")
        elif args.command == "send":
            shown = sys.stderr.isatty()
            show = lambda done: print(f"\rSending {100 * done:3.0f} %", end="", file=sys.stderr, flush=True)
            try:
                send_clip(args.clip, args.port, show if shown else None)
            finally:
                if shown:
                    print(file=sys.stderr)
            print("The clip is on the device.")
        elif args.command == "ui":
            _ui(args)
    except PixeliniError as e:
        print(f"pixelini: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"pixelini: {e.filename or 'file error'}: {e.strerror or e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
