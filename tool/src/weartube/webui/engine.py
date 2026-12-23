"""Clip preparation behind the browser UI: sources, cached frames, clips and background jobs."""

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

import numpy as np

HEADER_SIZE = 32
ENTRY_SIZE = 8
FULL_FRAME_SIZE = 2306
MAX_CLIP_SIZE = 0xF0000
MAX_FRAMES = 6000  # keeps one preview near 100 MB per stage
GRAY_CACHE_BYTES = 256 * 1024 * 1024
KEEP_SOURCES = 3
KEEP_CLIPS = 4
BATTERIES = {"CR2032": 220, "CR2016": 90}

# Only these settings change what ffmpeg has to do.
GRAY_KEYS = ("fps", "start", "duration", "crop_zoom", "crop_x", "crop_y")

LIMITS = {
    "fps": (1, 30),
    "start": (0, 86400),
    "duration": (0.05, 6000),
    "crop_zoom": (1, 8),
    "crop_x": (0, 1),
    "crop_y": (0, 1),
    "brightness": (-1, 1),
    "contrast": (0, 4),
    "gamma": (0.1, 5),
    "sharpness": (0, 5),
    "loop_start_s": (0, 6000),
    "skip_threshold": (0, 128),
}
DITHERS = ("bayer4", "bayer8", "floyd", "threshold")


class UserError(Exception):
    """A problem to show to the user as it is."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Superseded(Exception):
    """A newer request from the same page made this one pointless."""


class Cancelled(Exception):
    pass


def default_backend() -> SimpleNamespace:
    from weartube import clipformat, convert, device, power, source

    return SimpleNamespace(
        clipformat=clipformat, convert=convert, device=device, power=power, source=source
    )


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


@dataclasses.dataclass
class Prepared:
    id: str
    data: bytes
    frames: bytes  # packed rows, LSB = leftmost, 2048 bytes per table entry
    name: str
    complete: bool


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
        self.tmp = Path(tempfile.mkdtemp(prefix="weartube-"))
        self.lock = threading.Lock()  # guards the dictionaries below
        self.work = threading.Lock()  # one conversion at a time
        self.sources: OrderedDict[str, Source] = OrderedDict()
        self.clips: OrderedDict[str, Prepared] = OrderedDict()
        self.jobs: OrderedDict[str, Job] = OrderedDict()
        self.latest: OrderedDict[str, int] = OrderedDict()
        self.gray: OrderedDict[tuple, np.ndarray] = OrderedDict()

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
            with self.work:
                for key in [k for k in self.gray if k[0] == item.id]:
                    del self.gray[key]
        return source

    # Conversion

    def settings(self, raw: dict):
        if not isinstance(raw, dict):
            raise UserError("The settings are not valid.")
        values = {}
        for key, value in raw.items():
            if key == "invert":
                if not isinstance(value, bool):
                    raise UserError("Invert must be on or off.")
            elif key == "dither":
                if value not in DITHERS:
                    raise UserError("Unknown shading.")
            elif key in LIMITS:
                low, high = LIMITS[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise UserError(f"{key} must be a number.")
                if not low <= value <= high:  # also refuses NaN
                    raise UserError(f"{key} must be from {low} to {high}.")
                value = int(value) if key == "skip_threshold" else float(value)
            else:
                raise UserError(f"Unknown setting: {key}")
            values[key] = value
        settings = self.backend.convert.ConvertSettings(**values)
        if settings.fps * settings.duration > MAX_FRAMES + 0.5:
            raise UserError(
                f"That is more than {MAX_FRAMES} frames. Shorten the clip or lower the frame rate."
            )
        return settings

    def prepare(self, source_id: str, raw: dict, client: str = "", seq: int = 0) -> dict:
        settings = self.settings(raw)
        with self.lock:
            source = self.sources.get(source_id)
            if source is None:
                raise UserError("This video is no longer loaded. Load it again.", 404)
            if seq < self.latest.get(client, 0):
                raise Superseded
            self.latest[client] = seq
            self.latest.move_to_end(client)
            while len(self.latest) > 64:
                self.latest.popitem(last=False)

        def check():
            with self.lock:
                if self.latest.get(client, seq) != seq:
                    raise Superseded

        with self.work:
            check()
            gray = self._gray(source, settings)
            check()
            try:
                mono = self.backend.convert.to_mono(gray, settings)
                check()
                data, note = self._encode(mono, settings, check)
                check()
                states = self.backend.clipformat.render_clip(data)
                parsed = self.backend.clipformat.parse_clip(data)
                stats = self.backend.clipformat.clip_stats(data)
            except (Superseded, UserError):
                raise
            except Exception as error:
                raise UserError(describe(error), 422) from error
        clip = Prepared(
            secrets.token_hex(8),
            data,
            np.packbits(states, axis=-1, bitorder="little").tobytes(),
            source.name,
            note is None,
        )
        with self.lock:
            self.clips[clip.id] = clip
            while len(self.clips) > KEEP_CLIPS:
                self.clips.popitem(last=False)
        return {
            "clip": clip.id,
            "stats": {k: _plain(v) for k, v in stats.items()},
            "loop_start": int(parsed.loop_start),
            "line_counts": [int(n) for n in parsed.line_counts],
            "battery": self._battery(stats),
            "too_big": note,
        }

    def _gray(self, source: Source, settings) -> np.ndarray:
        key = (source.id, *(getattr(settings, k) for k in GRAY_KEYS))
        if key in self.gray:
            self.gray.move_to_end(key)
            return self.gray[key]
        try:
            gray = self.backend.convert.load_gray(source.path, settings)
        except Exception as error:
            raise UserError(describe(error).replace(str(source.path), "the video"), 422) from error
        if len(gray) == 0:
            raise UserError("There are no frames in this part of the video. Choose an earlier start.", 422)
        gray.setflags(write=False)
        self.gray[key] = gray
        while len(self.gray) > 1 and sum(g.nbytes for g in self.gray.values()) > GRAY_CACHE_BYTES:
            self.gray.popitem(last=False)
        return gray

    def _encode(self, mono: np.ndarray, settings, check) -> tuple[bytes, dict | None]:
        """Encodes the clip. If it is too big, encodes the longest beginning that fits instead."""
        total = len(mono)
        loop = min(max(round(settings.loop_start_s * settings.fps), 0), total - 1)

        def encode(count: int) -> bytes:
            return self.backend.clipformat.encode_clip(
                mono[:count],
                settings.fps,
                loop_start=loop if loop < count else 0,
                skip_threshold=settings.skip_threshold,
            )

        try:
            data = encode(total)
            if len(data) <= MAX_CLIP_SIZE:
                return data, None
        except Exception:
            worst = HEADER_SIZE + (total + 1) * (ENTRY_SIZE + FULL_FRAME_SIZE)
            if worst <= MAX_CLIP_SIZE:
                raise  # it can't be about the size
        # This many frames always fit, whatever they show.
        good = (MAX_CLIP_SIZE - HEADER_SIZE) // (ENTRY_SIZE + FULL_FRAME_SIZE) - 1
        best = encode(good)
        bad = total
        while bad - good > max(1, good // 100):
            check()
            # Aim where the size so far predicts the limit, but always make progress.
            guess = int(good * MAX_CLIP_SIZE / len(best))
            step = max(1, (bad - good) // 8)
            middle = min(max(guess, good + step), bad - step)
            try:
                data = encode(middle)
                fits = len(data) <= MAX_CLIP_SIZE
            except Exception:
                fits = False
            if fits:
                good, best = middle, data
            else:
                bad = middle
        return best, {
            "fits_s": math.floor(good / settings.fps * 10) / 10,
            "wanted_s": total / settings.fps,
            "estimated_size": int(len(best) * total / good),
        }

    def _battery(self, stats: dict) -> dict | None:
        try:
            model = self.backend.power.load_model()
            days = {}
            for name, capacity in BATTERIES.items():
                result = self.backend.power.estimate(stats, model, capacity)
                days[name] = float(result["days"])
                average = float(result["avg_ua"])
            return {
                "days": days,
                "avg_ua": average,
                "measured": bool(model.get("measured", False)),
                "note": str(model.get("note", "")),
            }
        except Exception as error:  # the preview is still useful without an estimate
            return {"error": describe(error)}

    def clip(self, clip_id: str, complete: bool = False) -> Prepared:
        with self.lock:
            clip = self.clips.get(clip_id)
        if clip is None:
            raise UserError("This preview is out of date. Change a setting to make it again.", 404)
        if complete and not clip.complete:
            raise UserError("The clip is too big for the device. Shorten it first.", 409)
        return clip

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

    def flash(self, clip_id: str) -> Job:
        clip = self.clip(clip_id, complete=True)

        def work(job: Job) -> dict:
            directory = self.new_dir()
            try:
                path = directory / "clip.wtv"
                path.write_bytes(clip.data)
                self.backend.device.write_clip(path, progress=lambda *args: read_progress(job, args))
            finally:
                shutil.rmtree(directory, ignore_errors=True)
            return {"clip": clip.id}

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


def _plain(value):
    return value.item() if isinstance(value, np.generic) else value
