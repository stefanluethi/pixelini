"""Local web server for the browser UI. Standard library only."""

from __future__ import annotations

import errno
import json
import re
import secrets
import shutil
import signal
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .engine import MAX_CLIP_SIZE, MAX_FRAMES, Engine, Superseded, UserError, describe

HOST = "127.0.0.1"
MAX_UPLOAD = 4 * 1024**3
MAX_JSON = 64 * 1024
CHUNK = 1024 * 1024
STATIC = Path(__file__).parent / "static"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
}
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, engine: Engine, max_upload: int = MAX_UPLOAD):
        super().__init__((HOST, port), Handler)
        self.engine = engine
        self.max_upload = max_upload
        self.token = secrets.token_urlsafe(24)
        actual = self.server_address[1]
        self.hosts = {f"127.0.0.1:{actual}", f"localhost:{actual}"}
        self.url = f"http://127.0.0.1:{actual}/"

    def handle_error(self, request, client_address):
        # A browser that drops a connection is normal, for example for an outdated preview.
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"
    server_version = "pixelini"
    sys_version = ""
    timeout = 60

    def log_message(self, format, *args):
        pass

    # Replies

    def reply(self, status: int, body: bytes, kind: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in {**SECURITY_HEADERS, **(extra or {})}.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def reply_json(self, value, status: int = 200):
        self.reply(status, json.dumps(value).encode(), "application/json")

    def run(self, action):
        try:
            action()
        except Superseded:
            self.reply_json({"error": "Replaced by a newer change.", "superseded": True}, 409)
        except UserError as error:
            self.reply_json({"error": str(error)}, error.status)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as error:
            self.close_connection = True
            self.log_error("%s", error)
            self.reply_json({"error": f"Something went wrong. {describe(error)}"}, 500)

    # Requests

    def check_host(self):
        if self.headers.get("Host", "").lower() not in self.server.hosts:
            self.close_connection = True
            raise UserError("This address is not allowed.", 403)

    def do_GET(self):
        self.run(self.get)

    do_HEAD = do_GET

    def do_POST(self):
        self.run(self.post)

    def get(self):
        self.check_host()
        path = urlsplit(self.path).path
        engine = self.server.engine
        if path in FILES:
            name, kind = FILES[path]
            body = (STATIC / name).read_bytes()
            if path == "/":
                body = body.replace(b"%TOKEN%", self.server.token.encode())
            self.reply(200, body, kind)
        elif path == "/api/info":
            self.reply_json(
                {"max_size": MAX_CLIP_SIZE, "max_frames": MAX_FRAMES, "max_upload": self.server.max_upload}
            )
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{16})", path):
            self.reply_json(engine.job(match[1]).public())
        elif match := re.fullmatch(r"/api/clips/([0-9a-f]{16})/frames", path):
            self.reply(200, engine.clip(match[1]).frames, "application/octet-stream")
        elif match := re.fullmatch(r"/api/clips/([0-9a-f]{16})/file", path):
            clip = engine.clip(match[1], complete=True)
            name = safe_name(clip.name) + ".wtv"
            self.reply(
                200,
                clip.data,
                "application/octet-stream",
                {"Content-Disposition": f'attachment; filename="{name}"'},
            )
        else:
            raise UserError("Not found.", 404)

    def post(self):
        # Until the body is read, the connection can't be used for another request.
        self.close_connection = True
        self.check_host()
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() not in {f"http://{h}" for h in self.server.hosts}:
            raise UserError("Requests from other websites are not allowed.", 403)
        token = self.headers.get("X-Pixelini-Token", "")
        if not secrets.compare_digest(token.encode("latin-1", "replace"), self.server.token.encode()):
            raise UserError("This page is from an earlier run. Reload it.", 403)
        path = urlsplit(self.path).path
        engine = self.server.engine
        if path == "/api/upload":
            self.upload()
        elif path == "/api/fetch":
            self.reply_json(engine.fetch(self.body().get("url")).public(), 202)
        elif path == "/api/prepare":
            body = self.body()
            seq = body.get("seq", 0)
            if not isinstance(seq, int):
                raise UserError("The request is not valid.")
            self.reply_json(
                engine.prepare(
                    str(body.get("source")), body.get("settings", {}), str(body.get("client", ""))[:64], seq
                )
            )
        elif path == "/api/flash":
            self.reply_json(engine.flash(str(self.body().get("clip"))).public(), 202)
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{16})/cancel", path):
            self.body()
            job = engine.job(match[1])
            if job.kind == "flash":
                raise UserError("Writing to the board can't be stopped halfway.", 409)
            job.cancel.set()
            self.reply_json(job.public())
        else:
            raise UserError("Not found.", 404)

    def length(self, limit: int, message: str) -> int:
        raw = self.headers.get("Content-Length", "")
        if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,18}", raw):
            raise UserError("The request needs a length.", 411)
        if int(raw) > limit:
            raise UserError(message, 413)
        return int(raw)

    def body(self) -> dict:
        length = self.length(MAX_JSON, "The request is too big.")
        raw = self.rfile.read(length)
        if len(raw) == length:
            self.close_connection = self.headers.get("Connection", "").lower() == "close"
        try:
            value = json.loads(raw or b"{}")
        except ValueError:
            value = None
        if not isinstance(value, dict):
            raise UserError("The request is not valid.")
        return value

    def upload(self):
        size = self.length(
            self.server.max_upload,
            f"The file is too big. The limit is {self.server.max_upload / 1024**3:.3g} GB.",
        )
        if size == 0:
            raise UserError("The file is empty.")
        engine = self.server.engine
        if shutil.disk_usage(engine.tmp).free < size + 256 * 1024**2:
            raise UserError(f"There is not enough free space in {engine.tmp.parent}.", 507)
        directory = engine.new_dir()
        try:
            path = directory / "video"
            with path.open("wb") as out:
                left = size
                while left:
                    chunk = self.rfile.read(min(CHUNK, left))
                    if not chunk:
                        raise ConnectionError("upload stopped")
                    out.write(chunk)
                    left -= len(chunk)
            self.close_connection = False
            # The name is only ever shown and used to suggest a file name.
            name = Path(unquote(self.headers.get("X-File-Name", ""))[:300]).stem or "Video"
            source = engine.add_source(path, name)
        except BaseException:
            shutil.rmtree(directory, ignore_errors=True)
            raise
        self.reply_json(source.public())


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:60].strip("-") or "clip"


def main(port: int = 8128, open_browser: bool = True) -> None:
    engine = Engine()
    try:
        if threading.current_thread() is threading.main_thread():
            # Closing the terminal should clean up like Ctrl+C does.
            for name in ("SIGTERM", "SIGHUP"):
                if hasattr(signal, name):
                    signal.signal(getattr(signal, name), signal.default_int_handler)
        try:
            server = Server(port, engine)
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
            raise SystemExit(
                f"Port {port} is in use. Pixelini may already be running at http://127.0.0.1:{port}/"
            ) from None
        with server:
            print(f"Pixelini is running at {server.url}\nPress Ctrl+C to stop.", flush=True)
            if open_browser:
                threading.Thread(target=webbrowser.open, args=(server.url,), daemon=True).start()
            try:
                server.serve_forever(poll_interval=0.2)
            except KeyboardInterrupt:
                print("\nStopping." + (" Waiting for the board to finish." if engine.flashing() else ""), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        engine.close()
