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
from urllib.parse import parse_qsl, unquote, urlsplit

from .engine import MAX_CLIP_SIZE, Engine, UserError, describe

HOST = "127.0.0.1"
MAX_UPLOAD = 4 * 1024**3
MAX_JSON = 64 * 1024
CHUNK = 1024 * 1024
STATIC = Path(__file__).parent / "static"
KINDS = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".webmanifest": "application/manifest+json",
}
FILES = {f"/{f.name}": f for f in STATIC.iterdir() if f.suffix in KINDS and f.name != "index.html"}
FILES["/"] = STATIC / "index.html"
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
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
            body = FILES[path].read_bytes()
            if path == "/":
                body = body.replace(b"%TOKEN%", self.server.token.encode())
            self.reply(200, body, KINDS[FILES[path].suffix])
        elif path == "/api/info":
            self.reply_json({"max_size": MAX_CLIP_SIZE, "max_upload": self.server.max_upload})
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{16})", path):
            self.reply_json(engine.job(match[1]).public())
        elif match := re.fullmatch(r"/api/sources/([0-9a-f]{16})/frames", path):
            query = dict(parse_qsl(urlsplit(self.path).query))
            self.reply(200, engine.frames(match[1], query), "application/octet-stream")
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
        elif path == "/api/flash":
            self.reply_json(engine.flash(self.raw(MAX_CLIP_SIZE, "The clip is too big.")).public(), 202)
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

    def raw(self, limit: int, message: str) -> bytes:
        length = self.length(limit, message)
        raw = self.rfile.read(length)
        if len(raw) == length:
            self.close_connection = self.headers.get("Connection", "").lower() == "close"
        return raw

    def body(self) -> dict:
        raw = self.raw(MAX_JSON, "The request is too big.")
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
