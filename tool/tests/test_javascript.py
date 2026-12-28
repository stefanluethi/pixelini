"""The page's JavaScript against the Python code and a simulated Pixelini. Runs in Node.js, without a browser."""

import base64
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from pixelini import clipformat, convert, power
from pixelini.webui.server import STATIC

HERE = Path(__file__).parent


def _node():
    try:
        import nodejs_wheel

        node = Path(nodejs_wheel.__file__).parent / "bin" / "node"
        if node.exists():
            return str(node)
    except ImportError:
        pass
    return shutil.which("node")


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node = _node()
    if not node:
        pytest.skip("Node.js is not installed")
    folder = tmp_path_factory.mktemp("js")
    fake = (HERE / "fake_pixelini.js").read_text().replace("@@STATIC@@", STATIC.as_uri())
    (folder / "fake.mjs").write_text(fake)

    def run(code, value=None):
        """Runs `code`, which has the input as `input` and gives the result to `out()`."""
        script = f"""
import * as convert from "{STATIC.as_uri()}/convert.js";
import * as clip from "{STATIC.as_uri()}/clip.js";
import * as device from "{STATIC.as_uri()}/device.js";
import {{ fakeBluetooth }} from "./fake.mjs";
import {{ readFileSync }} from "node:fs";
const input = JSON.parse(readFileSync(0, "utf8")), out = (v) => console.log(JSON.stringify(v));
const bytes = (text) => Uint8Array.from(Buffer.from(text, "base64")), text = (b) => Buffer.from(b).toString("base64");
{code}"""
        (folder / "test.mjs").write_text(script)
        result = subprocess.run([node, "test.mjs"], cwd=folder, input=json.dumps(value), capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    return run


def packed(frames):
    return base64.b64encode(np.packbits(frames, axis=2, bitorder="little").tobytes()).decode()


ENCODE = """
const all = bytes(input.frames), frames = [];
for (let i = 0; i < all.length; i += 2048) frames.push(new Uint32Array(all.slice(i, i + 2048).buffer));
input.same?.forEach((from, i) => { frames[i] = frames[from]; });
const plan = clip.planClip(frames, input.fps, input.loop, input.skip);
out([text(clip.writeClip(plan)), text(clip.writeClip(plan, true)), plan.linesPerSecond, plan.updatesPerSecond, plan.seconds,
  clip.batteryDays(plan, input.model, 220)]);
"""


@pytest.mark.parametrize("fps, loop, skip", [(10, 0, 0), (7.5, 11, 3), (30, 39, 9), (1, 1, 40)])
def test_encoder_matches_python(run, fps, loop, skip):
    rng = np.random.default_rng(4)
    frames = np.repeat(rng.random((1, 128, 128)) < 0.5, 40, axis=0)
    for i in range(1, 40):  # some pixels change, in some frames none
        frames[i] = frames[i - 1] ^ (rng.random((128, 128)) < rng.choice([0, 0.002, 0.03]))
    same = [next(j for j in range(i + 1) if np.array_equal(frames[i], frames[j])) for i in range(40)]
    model = power.load_model()
    for objects in (None, same):  # repeated pictures as copies, and as the same object
        value = {"frames": packed(frames), "fps": fps, "loop": loop, "skip": skip, "same": objects, "model": model}
        upright, rotated, lines, updates, seconds, days = run(ENCODE, value)
        expected = clipformat.encode_clip(frames, fps, loop, skip)
        assert base64.b64decode(upright) == expected
        assert base64.b64decode(rotated) == clipformat.rotate_clip(expected)
        stats = clipformat.clip_stats(expected)
        assert (lines, updates, seconds) == pytest.approx((stats["lines_per_s"], stats["updates_per_s"], stats["duration_s"]))
        assert days == pytest.approx(power.estimate(stats, model, 220)["days"])


@pytest.mark.parametrize(
    "look",
    [
        {},
        {"dither": "bayer8", "brightness": 0.1, "contrast": 1.4},
        {"dither": "floyd", "gamma": 1.5},
        {"dither": "threshold", "sharpness": 2.0, "invert": True},
    ],
)
def test_conversion_matches_python(run, look):
    y, x = np.mgrid[0:128, 0:128]
    gray = (127 + 60 * np.sin(x / 9) + 60 * np.cos(y / 14 + x / 40)).astype(np.uint8)
    result = run(
        """const frame = { x: 0, y: 0, scale: 1, w: 128, h: 128, data: bytes(input.gray) }, look = { ...convert.LOOK, ...input.look };
        const level = convert.scaleSquare(frame, convert.cropSquare(128, 128, look));
        out(text(new Uint8Array(convert.toMono(level, look).buffer)));""",
        {"gray": base64.b64encode(gray.tobytes()).decode(), "look": look},
    )
    ours = np.unpackbits(np.frombuffer(base64.b64decode(result), np.uint8), bitorder="little").reshape(128, 128)
    theirs = convert.to_mono(gray[None], convert.ConvertSettings(**look))[0]
    # Python rounds to 32 bits in between. In error diffusion one different pixel moves its neighbours.
    assert (ours != theirs).mean() < (0.02 if look.get("dither") == "floyd" else 0.001)


def test_crop_and_scale(run):
    ramp = np.tile(np.arange(200, dtype=np.uint8), (100, 1))
    result = run(
        """const frame = { x: 40, y: 0, scale: 0.5, w: 200, h: 100, data: bytes(input) };
        const square = convert.cropSquare(500, 200, { zoom: 2, cx: 0.5, cy: 0 });
        out([square, [...convert.scaleSquare(frame, square, 4)].map((v) => v * 255)]);""",
        base64.b64encode(ramp.tobytes()).decode(),
    )
    square, levels = result
    assert square == {"x": 200, "y": 0, "side": 100}
    # Source pixels 200..300 are columns 80..130 of the frame; each output pixel averages 12.5 of them.
    assert levels == pytest.approx([80 + 12.5 * (i % 4) + 5.75 + 0.0 for i in range(16)], abs=0.3)


def test_power_model_is_the_same():
    text = (STATIC / "app.js").read_text()
    numbers = dict(re.findall(r"(\w+): ([\d.]+)", re.search(r"const POWER = \{(.*?)\}", text)[1]))
    model = power.load_model()
    assert {k: float(v) for k, v in numbers.items()} == {k: model[k] for k in ("sleep_ua", "update_uc", "line_uc")}


def test_offline_copy_has_every_file():
    listed = set(re.findall(r'"([\w-]+\.\w+)"', (STATIC / "sw.js").read_text().split("];")[0]))
    present = {f.name for f in STATIC.iterdir() if f.suffix != ".txt"}
    assert listed == present - {"index.html", "sw.js"}


DEVICE = """
const fake = fakeBluetooth(input.options), told = [], lost = [];
Object.defineProperty(globalThis, "navigator", { value: { bluetooth: fake.bluetooth }, configurable: true });
const data = Uint8Array.from({ length: input.size ?? 5001 }, (_, i) => (i * 7) % 251);
const same = (a, b) => !!a && Buffer.compare(Buffer.from(a), Buffer.from(b)) === 0;
const fails = async (work) => { try { await work(); return null; } catch (e) { return e instanceof device.DeviceError ? e.message : `BUG ${e.stack}`; } };
let p;
const open = async () => { p = await device.Pixelini.choose(() => lost.push(1)); };
"""


@pytest.mark.parametrize("options", [{}, {"maxWrite": 20}, {"maxWrite": 512, "rotated": False}])
def test_send_clip(run, options):
    ok, rotated, last = run(
        DEVICE + "await open(); let turned; await p.sendClip(data.length, (r) => { turned = r; return data; }, (v) => told.push(v));"
        "out([same(fake.clip, data), turned, told.at(-1)]);",
        {"options": options},
    )
    assert ok and last == 1 and rotated == options.get("rotated", True)


def test_lost_packets_are_repeated(run):
    code = DEVICE.replace("let p;", "const real = setTimeout; globalThis.setTimeout = (f, ms, ...a) => real(f, ms > 1000 ? 60 : ms, ...a);"
        "const now = Date.now; Date.now = () => now() * 50; let p;")  # fmt: skip
    ok, writes = run(code + "await open(); await p.sendClip(data.length, () => data, () => {}); out([same(fake.clip, data), fake.writes]);",
        {"options": {"loseEvery": 13}})  # fmt: skip
    assert ok and writes > 25


def test_device_problems_are_explained(run):
    messages = run(
        DEVICE + """await open();
        const all = [await fails(() => p.sendClip(300000, () => data, () => {}))];
        fake.status = { E: 3 }; all.push(await fails(() => p.sendClip(data.length, () => data, () => {})));
        fake.status = { U: 4 }; all.push(await fails(() => p.sendFirmware(data, () => {})));
        fake.status = { I: 5 }; all.push(await fails(() => p.sendFirmware(data, () => {})));
        fake.status = {}; all.push(await fails(() => p.sendClip(data.length, () => data, () => fake.drop())));
        out([all, lost.length]);""",
        {"options": {}},
    )
    texts, lost = messages
    for text, part in zip(texts, ["holds only 232 KB", "damaged", "battery", "not firmware", "lost"], strict=True):
        assert part in text
    assert lost == 1


def test_settings_survive_the_way_there_and_back(run):
    before, after = run(
        DEVICE + "await open(); const before = p.settings; await p.saveSettings({ name: 'Käthe und Zoë 🎈🎈', offAfter: 600, opens: 255, games: 3 });"
        "out([before, p.settings]);",
        {"options": {}},
    )
    assert before == {"shake": 1, "offAfter": 300, "leaveGame": 60, "games": 1, "opens": 0, "name": "Pixelini"}
    # The name has 16 bytes: a character that doesn't fit is left out as a whole.
    assert after == {**before, "name": "Käthe und Zoë ", "offAfter": 600, "opens": 255, "games": 3}


def test_firmware_update(run):
    ok, version, steps, lost, connections = run(
        DEVICE + """await open(); await p.sendFirmware(data, (step) => { if (told.at(-1) !== step) told.push(step); });
        out([same(fake.firmware, data), p.info.version, told, lost.length, fake.connections]);""",
        {"options": {}},
    )
    assert ok and version == "0.4" and steps == [0, 1, 2] and lost == 0 and connections == 2


def test_choosing_nothing_is_not_an_error(run):
    assert run(DEVICE + "await open(); out(p);", {"options": {"cancelled": True}}) is None
