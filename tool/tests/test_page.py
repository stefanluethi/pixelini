"""The whole page in a headless Firefox: as a hosted page with a simulated Pixelini, and behind the PC tool."""

import functools
import http.server
import shutil
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from conftest import ffmpeg

from pixelini import clipformat
from pixelini.webui.engine import Engine, default_backend
from pixelini.webui.server import STATIC, Server

webdriver = pytest.importorskip("selenium.webdriver")
if not shutil.which("firefox"):
    pytest.skip("Firefox is not installed", allow_module_level=True)
HERE = Path(__file__).parent


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    folder = tmp_path_factory.mktemp("media")
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25", "-t", 3, "-c:v", "libvpx", folder / "Bars.webm")
    ffmpeg("-f", "lavfi", "-i", "mandelbrot=size=600x400", "-frames:v", 1, folder / "Set.png")
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=160x120:rate=5", "-t", 2, folder / "Moving.gif")
    (folder / "Broken.mp4").write_bytes(b"no video")
    return folder


@pytest.fixture(scope="module")
def browser():
    options = webdriver.FirefoxOptions()
    options.add_argument("--headless")
    options.set_preference("ui.prefersReducedMotion", 1)  # the player stands still
    try:
        driver = webdriver.Firefox(options=options)
    except Exception as error:
        pytest.skip(f"Firefox can't be controlled: {error}")
    driver.set_window_size(450, 900)
    driver.set_script_timeout(30)
    yield driver
    driver.quit()


class Page:
    def __init__(self, driver, url):
        self.driver = driver
        driver.get(url)
        self.run("window.problems = []; addEventListener('error', (e) => problems.push(e.message));"
                 "addEventListener('unhandledrejection', (e) => problems.push(String(e.reason)));"
                 "addEventListener('securitypolicyviolation', (e) => problems.push(e.blockedURI + ' ' + e.violatedDirective));")  # fmt: skip

    def run(self, code, *args):
        return self.driver.execute_script(code, *args)

    def text(self, css):
        return self.run("return document.querySelector(arguments[0])?.textContent ?? ''", css)

    def until(self, code, what, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if value := self.run(f"return {code}"):
                return value
            time.sleep(0.05)
        raise AssertionError(f"{what}: {self.text('#status-text')!r}, {self.text('.dock [data-send]')!r}, {self.run('return problems')}")

    def ready(self):
        time.sleep(0.25)  # changes are taken over after a short pause
        self.until("!document.querySelector('.dock [data-send]').disabled", "not ready to send")

    def click(self, css):
        self.run("document.querySelector(arguments[0]).click()", css)

    def set(self, css, value):
        self.run("const e = document.querySelector(arguments[0]); e.value = arguments[1];"
                 "for (const n of ['input', 'change']) e.dispatchEvent(new Event(n, { bubbles: true }));", css, value)  # fmt: skip

    def add(self, *files):
        self.driver.find_element("css selector", "#file").send_keys("\n".join(map(str, files)))

    def names(self):
        return self.run("return [...document.querySelectorAll('#reel [data-id]')].map((b) => b.ariaLabel)")

    def fits(self):
        assert self.run("return document.documentElement.scrollWidth <= innerWidth")


@pytest.fixture
def hosted(browser, tmp_path):
    """The files as on a normal web server, with a simulated Pixelini for the browser's Bluetooth."""
    site = tmp_path / "site"
    shutil.copytree(STATIC, site)
    fake = (HERE / "fake_pixelini.js").read_text().replace("@@STATIC@@", ".")
    (site / "fake.js").write_text(fake)
    (site / "firmware").mkdir()
    (site / "firmware/latest.json").write_text('{"version": "0.4", "file": "new.gbl", "games": [0, 1], "notes": "It adds Sand."}')
    (site / "firmware/new.gbl").write_bytes(bytes(range(256)) * 40)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    page = Page(browser, f"http://127.0.0.1:{server.server_address[1]}/")
    yield page
    assert page.run("return problems") == []
    browser.get("about:blank")
    server.shutdown()
    server.server_close()


def with_device(page):
    page.driver.execute_async_script(
        "const done = arguments[0]; import('./fake.js').then((m) => { window.fake = m.fakeBluetooth();"
        "Object.defineProperty(navigator, 'bluetooth', { value: fake.bluetooth, configurable: true }); done(); });"
    )


def sent_clip(page):
    return bytes(page.run("return fake.clip && [...fake.clip]"))


def test_mixed_show_is_sent(hosted, media):
    page = hosted
    page.ready()
    assert page.names() == ["Eye, video"]
    page.add(media / "Bars.webm", media / "Set.png", media / "Moving.gif", media / "Broken.mp4")
    page.until("document.querySelectorAll('#reel [data-id]').length === 3", "files not opened")
    assert "can't read Broken.mp4" in page.text("#status-text")
    assert page.names() == ["Bars, video", "Set, picture", "Moving, video"]  # the sample has gone
    page.ready()
    blank = """return [...document.querySelectorAll('#reel canvas')].filter((c) => {
        const { data } = c.getContext('2d').getImageData(0, 0, 64, 64), white = data.filter((v, i) => i % 4 === 0 && v).length;
        return white < 40 || white > 4056; }).length"""
    page.until(blank.removeprefix("return ") + " === 0", "blank thumbnails", 3)
    page.set("#number-start", 1)
    page.set("#number-length", 1.5)
    page.click("[data-speed='0.5']")
    page.set("#look-contrast", 1.5)
    page.set("#look-zoom", 2)
    page.ready()
    page.set("#fps", 8)
    page.click("#reel [data-id]:nth-child(2)")
    page.click("[data-do=less]")
    page.set("#loop", page.run("return document.querySelector('#loop').options[1].value"))
    page.ready()
    assert "plays only once" in page.text("#loop-hint")
    page.fits()

    with_device(page)
    page.click(".dock [data-send]")
    page.click("[data-do=connect]")
    page.until("fake.clip && document.querySelector('.dock [data-send]').textContent === 'Sent'", "not sent")
    data = sent_clip(page)
    clip = clipformat.parse_clip(data)
    assert clip.rotated and clip.fps == 8
    assert clip.frame_count == 24 + 16 + 16 and clip.loop_start == 24  # 1.5 s at half speed, 2 s, 2 s
    shown = clipformat.render_clip(data)
    assert (shown[24:40] == shown[24]).all() and (shown[0] != shown[23]).any()
    assert 0.05 < shown[24].mean() < 0.95


def test_show_survives_a_reload(hosted, media):
    page = hosted
    page.add(media / "Set.png", media / "Bars.webm")
    page.until("document.querySelectorAll('#reel [data-id]').length === 2", "files not opened")
    page.click("[data-do=right]")
    page.until("document.querySelector('#reel [data-id]').ariaLabel.startsWith('Bars')", "not moved")
    page.click("#reel [data-id]:nth-child(1)")
    page.click("[data-speed='0.25']")
    page.ready()
    page.driver.refresh()
    page.run("window.problems = []")
    page.until("document.querySelectorAll('#reel [data-id]').length === 2", "show not restored")
    page.ready()
    assert page.names() == ["Bars, video", "Set, picture"]
    assert page.run("return document.querySelector('[data-speed=\"0.25\"]').ariaPressed") == "true"
    for _ in range(2):
        page.click("[data-do=remove]")
        time.sleep(0.3)
    assert "The show is empty" in page.text("#item") and page.run("return document.querySelector('.dock [data-send]').disabled")


def test_games_settings_and_update(hosted):
    page = hosted
    page.ready()
    with_device(page)
    page.click("#link")
    page.click("[data-do=connect]")
    page.until("document.querySelector('#update')", "not connected")
    page.until("!document.querySelector('#update').disabled", "no update found")
    assert "It adds Sand." in page.text("#device") and "good, 3.0 V" in page.text("#device")
    assert "Needs 0.4" in page.text("#games") and "Planned" in page.text("#games")
    page.set("#set-offAfter", 600)
    page.until("fake.settings[2] + 256 * fake.settings[3] === 600", "setting not saved")
    page.until("document.querySelector('#set-offAfter').value === '600'", "setting not shown")
    page.click("#update")
    page.until("document.querySelector('[data-do=update]')", "no question")
    page.click("[data-do=update]")
    page.until("document.querySelector('#status-text').textContent === 'Updated to version 0.4.'", "not updated")
    assert page.run("return fake.firmware.length") == 256 * 40
    assert clipformat.parse_clip(sent_clip(page)).frame_count == 60  # the show came back
    page.click("#game-1")
    page.until("fake.settings[6] === 3", "game not switched on")
    page.until("document.querySelector('#opens').options.length === 3", "no list of games")
    page.run("fake.drop()")
    assert page.text("#status-text") == "Pixelini disconnected."
    for view in ("games", "device"):
        page.run("location.hash = arguments[0]", view)
        time.sleep(0.1)
        page.fits()


def test_browser_without_bluetooth(hosted):
    hosted.click("#link")
    assert "Chrome or Edge" in hosted.text("#dialog-body")
    hosted.click("[data-do=ok]")
    assert hosted.text("#link") == "Connect"


def test_behind_the_pc_tool(browser, media, tmp_path):
    written, backend = [], default_backend()
    backend.device = type("Board", (), {"write_clip": staticmethod(lambda path, progress=None: written.append(path.read_bytes()))})

    def fetch(url, folder, progress=None):
        return Path(shutil.copy(media / "Bars.webm", folder / "Linked.webm"))

    backend.source = type("Source", (), {"fetch": staticmethod(fetch)})
    engine = Engine(backend)
    server = Server(0, engine)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        page = Page(browser, server.url)
        page.ready()
        assert "of 960 KB" in page.text("#room")
        page.click("#add")
        page.set("#url", "https://youtu.be/abc")
        page.click("#url-form button")
        page.until("document.querySelector('#reel [data-id]').ariaLabel === 'Linked, video'", "link not loaded")
        page.add(media / "Bars.webm")
        page.until("document.querySelectorAll('#reel [data-id]').length === 2", "file not uploaded")
        page.set("#look-zoom", 3)
        page.ready()
        assert page.text(".dock [data-send]") == "Write to board"
        page.click(".dock [data-send]")
        page.until("document.querySelector('.dock [data-send]').textContent === 'Sent'", "not written")
        shown = clipformat.render_clip(written[0])
        assert len(shown) == 61 and np.array_equal(shown[60], shown[0])
        assert (shown[0] != shown[30]).any()  # only the second one is zoomed
        assert page.run("return problems") == []
    finally:
        browser.get("about:blank")
        server.shutdown()
        server.server_close()
        engine.close()
