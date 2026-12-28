"""What the page can't do itself: reading any video with ffmpeg, downloads and writing to the board."""

from __future__ import annotations

import dataclasses
import math
import re
import secrets
import shutil
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace

MAX_CLIP_SIZE = 0xF0000
MAX_FRAME_BYTES = 64 * 1024 * 1024  # in one reply
KEEP_SOURCES = 40

FRAME_LIMITS = {  # of a request for frames; the area is checked against the video
    "start": (0, 86400),
    "rate": (0.5, 60),
    "count": (1, 600),
    "x": (0, 100000),
    "y": (0, 100000),
    "w": (1, 100000),
    "h": (1, 100000),
    "out_w": (1, 1024),
    "out_h": (1, 1024),
}


class UserError(Exception):
    """A problem to show to the user as it is."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Cancelled(Exception):
    pass


def default_backend() -> SimpleNamespace:
    from pixelini import clipformat, convert, device, source

    return SimpleNamespace(clipformat=clipformat, convert=convert, device=device, source=source)


def describe(error: BaseException) -> str:
    text = str(error).strip()
    return text if text else type(error).__name__


@dataclasses.dataclass
class Source:
    id: str
    path: Path
    name: str
    info: dict

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, **self.info}


class Job:
    def __init__(self, kind: str):
        self.id = secrets.token_hex(8)
        self.kind = kind
        self.state = "running"
        self.progress: float | None = None
        self.message = ""
        self.result: dict | None = None
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None

    def public(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "progress": self.progress,
            "message": self.message,
            "result": self.result,
        }


class Engine:
    def __init__(self, backend=None):
        self.backend = backend or default_backend()
        self.tmp = Path(tempfile.mkdtemp(prefix="pixelini-"))
        self.lock = threading.Lock()  # guards the dictionaries below
        self.sources: OrderedDict[str, Source] = OrderedDict()
        self.jobs: OrderedDict[str, Job] = OrderedDict()

    # Sources

    def new_dir(self) -> Path:
        return Path(tempfile.mkdtemp(dir=self.tmp))

    def add_source(self, path: Path, name: str) -> Source:
        """Takes over `path`, which must be alone in a directory made by new_dir()."""
        try:
            raw = self.backend.convert.probe(path)
            info = {k: float(raw.get(k) or 0) for k in ("duration", "width", "height", "fps")}
            if not all(math.isfinite(v) for v in info.values()) or info["duration"] <= 0:
                raise UserError("This file has no video with a known length.")
        except UserError:
            raise
        except Exception as error:
            reason = describe(error).replace(str(path), "the file")
            raise UserError(f"This file can't be used. {reason}") from error
        source = Source(secrets.token_hex(8), path, name, info)
        with self.lock:
            self.sources[source.id] = source
            old = []
            while len(self.sources) > KEEP_SOURCES:
                old.append(self.sources.popitem(last=False)[1])
        for item in old:
            shutil.rmtree(item.path.parent, ignore_errors=True)
        return source

    def frames(self, source_id: str, query: dict[str, str]) -> bytes:
        """Grey frames of a part of the picture, one after the other; fewer if the video ends early."""
        with self.lock:
            source = self.sources.get(source_id)
        if source is None:
            raise UserError("This video is no longer loaded. Load it again.", 404)
        values = {}
        for key, (low, high) in FRAME_LIMITS.items():
            try:
                value = float(query[key])
            except (KeyError, ValueError):
                raise UserError(f"{key} must be a number.") from None
            if not low <= value <= high:  # also refuses NaN
                raise UserError(f"{key} must be from {low} to {high}.")
            values[key] = int(value) if key in ("count", "out_w", "out_h") else value
        if values["count"] * values["out_w"] * values["out_h"] > MAX_FRAME_BYTES:
            raise UserError("That is too much for one request.")
        try:
            return self.backend.convert.read_frames(source.path, **values)
        except Exception as error:
            raise UserError(describe(error).replace(str(source.path), "the video"), 422) from error

    # Jobs

    def _start(self, kind: str, work) -> Job:
        job = Job(kind)

        def run():
            try:
                job.result = work(job)
                job.state = "done"
            except Cancelled:
                job.state = "cancelled"
            except BaseException as error:  # a job must always end in a final state
                job.message = describe(error)
                job.state = "cancelled" if job.cancel.is_set() else "error"

        with self.lock:
            if any(j.kind == kind and j.state == "running" for j in self.jobs.values()):
                busy = {"fetch": "A download is already running.", "flash": "The board is already being written."}
                raise UserError(busy[kind], 409)
            self.jobs[job.id] = job
            for key in [k for k, j in self.jobs.items() if j.state != "running"][:-10]:
                del self.jobs[key]
            job.thread = threading.Thread(target=run, name=kind, daemon=True)
            job.thread.start()
        return job

    def job(self, job_id: str) -> Job:
        with self.lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise UserError("Unknown task.", 404)
        return job

    def fetch(self, url) -> Job:
        url = url.strip() if isinstance(url, str) else ""
        if not re.fullmatch(r"https?://[^\s\x00-\x1f]{3,2000}", url):
            raise UserError("Paste a full link that starts with https://")

        def work(job: Job) -> dict:
            directory = self.new_dir()

            def progress(*args, **kwargs):
                if job.cancel.is_set():
                    raise Cancelled
                read_progress(job, args)

            try:
                path = Path(self.backend.source.fetch(url, directory, progress=progress))
                if job.cancel.is_set():
                    raise Cancelled
                if path.parent != directory:
                    raise UserError("The download ended up in an unexpected place.")
                return self.add_source(path, path.stem).public()
            except BaseException:
                shutil.rmtree(directory, ignore_errors=True)
                raise

        return self._start("fetch", work)

    def flash(self, data: bytes) -> Job:
        try:
            self.backend.clipformat.parse_clip(data)
        except Exception as error:
            raise UserError(describe(error)) from error

        def work(job: Job) -> dict:
            directory = self.new_dir()
            try:
                path = directory / "clip.wtv"
                path.write_bytes(data)
                self.backend.device.write_clip(path, progress=lambda *args: read_progress(job, args))
            finally:
                shutil.rmtree(directory, ignore_errors=True)
            return {}

        return self._start("flash", work)

    def flashing(self) -> bool:
        with self.lock:
            return any(j.kind == "flash" and j.state == "running" for j in self.jobs.values())

    def close(self) -> None:
        with self.lock:
            running = [j for j in self.jobs.values() if j.state == "running"]
        for job in running:
            job.cancel.set()
        try:
            for job in running:
                # Interrupting a write would leave half a clip on the board.
                job.thread.join(200 if job.kind == "flash" else 3)
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)


def read_progress(job: Job, args: tuple) -> None:
    """Accepts a fraction, a text or both, in any order."""
    for value in args:
        if isinstance(value, str):
            job.message = value[:200]
        elif isinstance(value, (int, float)) and math.isfinite(value):
            job.progress = min(max(float(value), 0.0), 1.0)
