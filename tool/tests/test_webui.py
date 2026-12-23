"""The browser UI's server. No ffmpeg, network or board: those parts are replaced by fakes."""

import http.client
import json
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from weartube import clipformat, convert, power
from weartube.webui.engine import MAX_CLIP_SIZE, Engine
from weartube.webui.server import FILES, Server, safe_name

MAX_UPLOAD = 1000


class Fakes:
    def __init__(self):
        self.gray_calls = 0
        self.noise = False
        self.flashed = []
        self.flash_may_end = threading.Event()
        self.flash_may_end.set()
        self.flash_error = None

    def probe(self, path):
        if path.read_bytes().startswith(b"bad"):
            raise convert.ConvertError(f"ffprobe could not read {path}")
        return {"duration": 60.0, "width": 640, "height": 360, "fps": 25.0}

    def load_gray(self, path, settings):
        self.gray_calls += 1
        count = settings.frame_limit
        if self.noise:
            return np.random.default_rng(1).integers(0, 256, (count, 128, 128), np.uint8)
        ramp = np.arange(128, dtype=np.uint8) * 2
        return np.stack([np.roll(np.tile(ramp, (128, 1)), i, axis=1) for i in range(count)])

    def fetch(self, url, dest_dir, progress=None):
        for step in range(500 if "slow" in url else 2):
            progress(step / 500)
            time.sleep(0.01)
        path = dest_dir / "abc.mp4"
        path.write_bytes(b"video")
        return path

    def write_clip(self, path, progress=None):
        self.flash_may_end.wait(5)
        if self.flash_error:
            raise RuntimeError(self.flash_error)
        self.flashed.append(path.read_bytes())


@pytest.fixture
def fakes():
    return Fakes()


@pytest.fixture
def server(fakes):
    backend = SimpleNamespace(
        clipformat=clipformat,
        power=power,
        convert=SimpleNamespace(
            ConvertSettings=convert.ConvertSettings,
            to_mono=convert.to_mono,
            probe=fakes.probe,
            load_gray=fakes.load_gray,
        ),
        source=fakes,
        device=fakes,
    )
    engine = Engine(backend)
    server = Server(0, engine, MAX_UPLOAD)
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    yield server
    fakes.flash_may_end.set()
    server.shutdown()
    server.server_close()
    engine.close()
    assert not engine.tmp.exists()


def call(server, method, path, body=None, token=True, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    headers = {k.replace("_", "-"): v for k, v in headers.items()}
    if token:
        headers["X-Weartube-Token"] = server.token
    if isinstance(body, dict):
        body = json.dumps(body)
    connection.request(method, path, body, headers)
    response = connection.getresponse()
    data = response.read()
    connection.close()
    if response.headers["Content-Type"] == "application/json":
        data = json.loads(data)
    return response.status, data, response.headers


def upload(server, name="My%20clip.mp4"):
    status, source, _ = call(server, "POST", "/api/upload", b"video", X_File_Name=name)
    assert status == 200, source
    return source


def prepare(server, source, seq=1, **settings):
    settings = {"duration": 2.0, **settings}
    return call(server, "POST", "/api/prepare", {"source": source["id"], "settings": settings, "seq": seq})[:2]


def wait_for(server, job):
    for _ in range(300):
        job = call(server, "GET", f"/api/jobs/{job['id']}")[1]
        if job["state"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("the job did not end")


def test_page_and_files(server):
    for path in FILES:
        status, body, headers = call(server, "GET", path, token=False)
        assert status == 200 and body
        assert "default-src 'self'" in headers["Content-Security-Policy"]
    page = call(server, "GET", "/")[1].decode()
    assert server.token in page and "%TOKEN%" not in page
    assert "://" not in page  # works offline


@pytest.mark.parametrize(
    "path", ["/nope", "/static/app.js", "/../engine.py", "/..%2fengine.py", "//etc/passwd", "/api/clips/../file"]
)
def test_unknown_paths(server, path):
    assert call(server, "GET", path)[0] == 404


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1", "evil.example:8128", ""])
def test_wrong_host(server, host):
    assert call(server, "GET", "/", Host=host)[0] == 403
    assert call(server, "POST", "/api/fetch", {}, Host=host)[0] == 403


@pytest.mark.parametrize("path", ["/api/upload", "/api/fetch", "/api/prepare", "/api/flash", "/api/jobs/0/cancel"])
def test_changes_need_token_and_same_origin(server, path):
    assert call(server, "POST", path, {}, token=False)[0] == 403
    assert call(server, "POST", path, {}, token=False, X_Weartube_Token="wrong")[0] == 403
    assert call(server, "POST", path, {}, Origin="https://evil.example")[0] == 403
    assert call(server, "POST", path, {}, Origin="null")[0] == 403


def test_upload(server):
    source = upload(server, "..%2F..%2Fetc%2Fpass%20wd.mp4")
    assert source["name"] == "pass wd" and source["duration"] == 60
    stored = server.engine.sources[source["id"]].path
    assert stored.name == "video" and stored.parent.parent == server.engine.tmp


def test_refused_uploads_leave_nothing_behind(server):
    assert call(server, "POST", "/api/upload", b"", Content_Length=str(MAX_UPLOAD + 1))[0] == 413
    assert call(server, "POST", "/api/upload", b"")[0] == 400
    assert call(server, "POST", "/api/upload", b"0\r\n\r\n", Transfer_Encoding="chunked")[0] == 411
    status, reply, _ = call(server, "POST", "/api/upload", b"bad file")
    assert status == 400 and str(server.engine.tmp) not in reply["error"]
    assert list(server.engine.tmp.iterdir()) == []


def test_only_recent_videos_are_kept(server):
    sources = [upload(server) for _ in range(4)]
    assert prepare(server, sources[0])[0] == 404
    assert prepare(server, sources[3])[0] == 200
    assert len(list(server.engine.tmp.iterdir())) == 3


def test_preview_is_the_rendered_clip(server, fakes):
    source = upload(server)
    status, reply = prepare(server, source, loop_start_s=0.5, skip_threshold=3)
    assert status == 200 and reply["too_big"] is None
    status, data, headers = call(server, "GET", f"/api/clips/{reply['clip']}/file")
    assert status == 200 and 'filename="My-clip.wtv"' in headers["Content-Disposition"]
    settings = convert.ConvertSettings(duration=2.0, loop_start_s=0.5, skip_threshold=3)
    assert data == convert.encode(convert.to_mono(fakes.load_gray(None, settings), settings), settings)

    frames = np.frombuffer(call(server, "GET", f"/api/clips/{reply['clip']}/frames")[1], np.uint8)
    shown = np.unpackbits(frames, bitorder="little").reshape(-1, 128, 128)
    assert np.array_equal(shown, clipformat.render_clip(data))
    clip = clipformat.parse_clip(data)
    assert reply["line_counts"] == clip.line_counts and reply["loop_start"] == clip.loop_start == 5
    days = reply["battery"]["days"]
    assert days["CR2032"] > days["CR2016"] > 0
    assert reply["battery"]["measured"] == power.load_model()["measured"]


def test_only_framing_and_timing_decode_again(server, fakes):
    source = upload(server)
    for settings in ({}, {"contrast": 2.0}, {"dither": "threshold", "invert": True}, {"skip_threshold": 5}):
        assert prepare(server, source, **settings)[0] == 200
    assert fakes.gray_calls == 1
    assert prepare(server, source, crop_zoom=2.0)[0] == 200
    assert fakes.gray_calls == 2


def test_too_big_clip_is_previewed_but_not_usable(server, fakes):
    fakes.noise = True
    source = upload(server)
    status, reply = prepare(server, source, duration=60.0, fps=10.0)
    assert status == 200
    big = reply["too_big"]
    assert 40 < big["fits_s"] < 43 and big["wanted_s"] == 60
    assert big["estimated_size"] > MAX_CLIP_SIZE >= reply["stats"]["size"]
    assert call(server, "GET", f"/api/clips/{reply['clip']}/frames")[0] == 200
    assert call(server, "GET", f"/api/clips/{reply['clip']}/file")[0] == 409
    assert call(server, "POST", "/api/flash", {"clip": reply["clip"]})[0] == 409
    status, reply = prepare(server, source, seq=2, duration=big["fits_s"], fps=10.0)
    assert reply["too_big"] is None


def test_older_requests_are_dropped(server):
    source = upload(server)
    assert prepare(server, source, seq=5)[0] == 200
    status, reply = prepare(server, source, seq=4)
    assert status == 409 and reply["superseded"]


@pytest.mark.parametrize(
    "settings",
    [{"fps": 0}, {"fps": "10"}, {"fps": float("nan")}, {"dither": "x"}, {"invert": 1}, {"other": 1}, {"duration": 6000.0}],
)
def test_bad_settings(server, settings):
    status, reply = prepare(server, upload(server), **settings)
    assert status == 400 and reply["error"]


def test_bad_requests(server):
    assert call(server, "POST", "/api/prepare", "[1]")[0] == 400
    assert call(server, "POST", "/api/prepare", "{")[0] == 400
    assert call(server, "POST", "/api/prepare", "x" * 70000)[0] == 413
    assert call(server, "PUT", "/api/prepare")[0] == 501


def test_download(server):
    for url in ("", "ftp://example.org/a", "--exec=x", "https://a b", None):
        assert call(server, "POST", "/api/fetch", {"url": url})[0] == 400
    status, job, _ = call(server, "POST", "/api/fetch", {"url": "https://youtu.be/abc"})
    assert status == 202
    job = wait_for(server, job)
    assert job["state"] == "done" and prepare(server, job["result"])[0] == 200


def test_cancel_download(server):
    job = call(server, "POST", "/api/fetch", {"url": "https://youtu.be/slow"})[1]
    assert call(server, "POST", "/api/fetch", {"url": "https://youtu.be/abc"})[0] == 409
    assert call(server, "POST", f"/api/jobs/{job['id']}/cancel", {})[0] == 200
    assert wait_for(server, job)["state"] == "cancelled"
    assert list(server.engine.tmp.iterdir()) == []


def test_write_to_board(server, fakes):
    clip = prepare(server, upload(server))[1]["clip"]
    data = call(server, "GET", f"/api/clips/{clip}/file")[1]
    fakes.flash_may_end.clear()
    status, job, _ = call(server, "POST", "/api/flash", {"clip": clip})
    assert status == 202
    assert call(server, "POST", "/api/flash", {"clip": clip})[0] == 409
    assert call(server, "POST", f"/api/jobs/{job['id']}/cancel", {})[0] == 409
    fakes.flash_may_end.set()
    assert wait_for(server, job)["state"] == "done"
    assert fakes.flashed == [data]

    fakes.flash_error = "No board found."
    job = wait_for(server, call(server, "POST", "/api/flash", {"clip": clip})[1])
    assert job["state"] == "error" and job["message"] == "No board found."


def test_safe_name():
    assert safe_name('a"b/../c\r\nd') == "a-b-c-d"
    assert safe_name("日本") == "clip"
