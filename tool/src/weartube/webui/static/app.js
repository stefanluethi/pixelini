"use strict";

const $ = (id) => document.getElementById(id);
const TOKEN = document.querySelector('meta[name="weartube-token"]').content;
const CLIENT = Math.random().toString(36).slice(2);
const SIZE = 128;
const FRAME_BYTES = (SIZE * SIZE) / 8;
const PANEL_MM = 23;

const CLIP_FIELDS = [
  { key: "start", label: "Start", unit: "s", min: 0, max: 60, step: 0.1, value: 0 },
  { key: "duration", label: "Length", unit: "s", min: 0.1, max: 60, step: 0.1, value: 10 },
  { key: "loop_start_s", label: "Repeat from", unit: "s", min: 0, max: 10, step: 0.1, value: 0,
    hint: "The part before this plays only once." },
  { key: "fps", label: "Frames per second", min: 1, max: 30, step: 1, value: 10 },
  { key: "crop_zoom", label: "Zoom", unit: "×", min: 1, max: 8, step: 0.05, value: 1 },
  { key: "crop_x", label: "Left or right", unit: "%", scale: 100, min: 0, max: 100, step: 1, value: 50 },
  { key: "crop_y", label: "Up or down", unit: "%", scale: 100, min: 0, max: 100, step: 1, value: 50,
    hint: "You can also drag the preview, and scroll to zoom." },
];
const PICTURE_FIELDS = [
  { key: "brightness", label: "Brightness", min: -1, max: 1, step: 0.02, value: 0 },
  { key: "contrast", label: "Contrast", min: 0, max: 4, step: 0.05, value: 1 },
  { key: "gamma", label: "Midtones", min: 0.2, max: 3, step: 0.05, value: 1 },
  { key: "sharpness", label: "Sharpness", min: 0, max: 5, step: 0.1, value: 0 },
  { key: "dither", label: "Shading", value: "bayer4", options: [
    ["bayer4", "Even dots"], ["bayer8", "Even dots, more greys"],
    ["floyd", "Scattered dots"], ["threshold", "Black and white only"]],
    hint: "Scattered dots flicker and drain the battery faster." },
  { key: "invert", label: "Swap black and white", value: false },
  { key: "skip_threshold", label: "Skip small changes", unit: "pixels", min: 0, max: 32, step: 1, value: 0,
    hint: "Higher saves battery and space, but leaves traces behind." },
];
const FFMPEG_KEYS = new Set(["start", "duration", "fps", "crop_zoom", "crop_x", "crop_y"]);

const inputs = {}; // key -> {field, get(), set(value), limit(min, max)}
let info = { max_size: 0xf0000, max_frames: 6000, max_upload: Infinity };
let source = null;
let clip = null; // what the preview shows: {id, frames, count, loop, lines, fps, tooBig}
let position = 0;
let playing = !matchMedia("(prefers-reduced-motion: reduce)").matches;

// Requests

class RequestError extends Error {
  constructor(message, superseded) { super(message); this.superseded = superseded; }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new RequestError("No answer from Weartube. Check that it is still running in the terminal.");
  }
  if (!response.ok) {
    const reply = await response.json().catch(() => ({}));
    throw new RequestError(reply.error || `The request failed (${response.status}).`, reply.superseded);
  }
  return response;
}

async function post(path, body, signal) {
  const response = await request(path, {
    method: "POST", signal, body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", "X-Weartube-Token": TOKEN },
  });
  return response.json();
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function finish(job, onProgress) {
  while (job.state === "running") {
    onProgress(job);
    await wait(300);
    job = await (await request(`/api/jobs/${job.id}`)).json();
  }
  if (job.state === "error") throw new RequestError(job.message);
  return job;
}

// Settings

function buildField(field, parent) {
  const row = document.createElement("div");
  row.className = "field";
  const id = `set-${field.key}`;
  const label = document.createElement("label");
  label.htmlFor = id;
  label.textContent = field.label;
  row.append(label);
  const changed = () => settingChanged(field.key);
  let api;

  if (field.options) {
    const select = document.createElement("select");
    select.id = id;
    for (const [value, text] of field.options) select.add(new Option(text, value));
    select.addEventListener("change", changed);
    row.append(select);
    api = { get: () => select.value, set: (value) => { select.value = value; } };
  } else if (typeof field.value === "boolean") {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.id = id;
    box.addEventListener("change", changed);
    row.classList.add("toggle");
    row.append(box);
    api = { get: () => box.checked, set: (value) => { box.checked = value; } };
  } else {
    const scale = field.scale || 1;
    const number = document.createElement("input");
    const range = document.createElement("input");
    number.type = "number";
    range.type = "range";
    number.id = id;
    range.setAttribute("aria-label", field.label);
    let value = field.value;
    const tidy = (exact) => +exact.toFixed(field.scale ? 0 : 2);
    const show = () => { number.value = tidy(value); range.value = value; };
    const put = (next) => {
      const min = +range.min, max = +range.max;
      value = Math.min(Math.max(Number.isFinite(next) ? next : value, min), max);
    };
    for (const input of [number, range]) {
      input.min = field.min; input.max = field.max; input.step = field.step;
    }
    range.addEventListener("input", () => { put(+range.value); number.value = tidy(value); changed(); });
    // Typing is applied at once, but only tidied up when the user leaves the field.
    number.addEventListener("input", () => {
      if (number.value === "") return;
      put(+number.value); range.value = value; changed();
    });
    number.addEventListener("change", show);
    const box = document.createElement("span");
    box.className = "unit";
    box.append(number);
    if (field.unit) box.append(field.unit);
    row.append(box, range);
    api = {
      get: () => value / scale,
      set: (next) => { put(next * scale); show(); },
      limit: (min, max) => {
        for (const input of [number, range]) { input.min = min; input.max = max; }
        put(value); show();
      },
      max: () => +range.max / scale,
    };
  }
  if (field.hint) {
    const hint = document.createElement("span");
    hint.className = "hint";
    hint.id = `${id}-hint`;
    hint.textContent = field.hint;
    row.querySelector(`#${id}`).setAttribute("aria-describedby", hint.id);
    row.append(hint);
  }
  parent.append(row);
  inputs[field.key] = api;
  api.set(field.value / (field.scale || 1) || field.value);
}

function buildControls(fields, section) {
  const head = document.createElement("div");
  head.className = "controls-head";
  const reset = document.createElement("button");
  reset.type = "button";
  reset.textContent = "Reset";
  reset.setAttribute("aria-label", `Reset ${section.querySelector("h2").textContent.toLowerCase()} settings`);
  reset.addEventListener("click", () => {
    resetFields(fields);
    updateLimits();
    schedule(0);
  });
  head.append(section.querySelector("h2"), reset);
  const group = document.createElement("fieldset");
  group.disabled = true;
  group.className = "fields controls";
  group.style.cssText = "border:0;margin:0;padding:0;min-width:0";
  section.append(head, group);
  for (const field of fields) buildField(field, group);
}

function resetFields(fields) {
  for (const field of fields) {
    inputs[field.key].set(field.scale ? field.value / field.scale : field.value);
  }
}

function updateLimits() {
  if (!source) return;
  const tenth = (value) => Math.max(0.1, Math.floor(value * 10 + 1e-6) / 10);
  inputs.start.limit(0, Math.max(0, tenth(source.duration) - 0.1));
  const rest = source.duration - inputs.start.get();
  inputs.duration.limit(0.1, tenth(Math.min(rest, info.max_frames / inputs.fps.get())));
  inputs.loop_start_s.limit(0, Math.max(0, +(inputs.duration.get() - 0.1).toFixed(1)));
}

function settingChanged(key) {
  if (["start", "duration", "fps"].includes(key)) updateLimits();
  schedule(FFMPEG_KEYS.has(key) ? 300 : 90);
}

function settings() {
  const values = {};
  for (const key in inputs) values[key] = inputs[key].get();
  values.crop_x = cropCentre("x", source.width);
  values.crop_y = cropCentre("y", source.height);
  return values;
}

/** Side of the square crop in pixels of the video. */
const cropSide = () => Math.min(source.width, source.height) / inputs.crop_zoom.get();

/** The sliders go from edge to edge of what the crop can reach; the converter wants its centre. */
function cropCentre(axis, full) {
  const half = cropSide() / full / 2;
  return Math.min(1, Math.max(0, half + inputs[`crop_${axis}`].get() * (1 - 2 * half)));
}

// Preview

let timer = 0;
let sequence = 0;
let pending = null;

function schedule(delay) {
  if (!source) return;
  clearTimeout(timer);
  // What is shown no longer matches the settings, so it must not be saved.
  setActions(false);
  timer = setTimeout(update, delay);
}

async function update() {
  if (pending) pending.abort();
  const mine = (pending = new AbortController());
  const slow = setTimeout(() => say("Updating the preview…"), 250);
  try {
    const result = await post("/api/prepare",
      { source: source.id, settings: settings(), client: CLIENT, seq: ++sequence }, mine.signal);
    const response = await request(`/api/clips/${result.clip}/frames`, { signal: mine.signal });
    const frames = new Uint8Array(await response.arrayBuffer());
    if (pending === mine) show(result, frames);
  } catch (error) {
    if (pending !== mine || error.name === "AbortError" || error.superseded) return;
    say(error.message, true);
    $("shorten").hidden = true;
  } finally {
    clearTimeout(slow);
    if (pending === mine) pending = null;
  }
}

function show(result, frames) {
  const first = !clip;
  clip = {
    id: result.clip, frames, count: result.stats.frames, loop: result.loop_start,
    lines: result.line_counts, fps: result.stats.fps, tooBig: result.too_big,
  };
  if (first || position > clip.count) position = 0;
  $("empty").hidden = true;
  $("player").hidden = false;
  $("position").max = clip.count - 1;
  showResults(result);
  if (!writing) sayAction("");
  setActions(!clip.tooBig);
  const big = clip.tooBig;
  $("shorten").hidden = !big;
  if (big) {
    say(`Too big for the device. Showing the first ${big.fits_s} s. ` +
        "Shorten it or use fewer frames per second.", true);
    $("shorten").textContent = `Shorten to ${big.fits_s} s`;
  } else {
    say("");
  }
  layout();
}

function showResults({ stats, battery, too_big: big }) {
  const kb = (bytes) => Math.ceil(bytes / 1024);
  const size = big ? big.estimated_size : stats.size;
  $("size").textContent = `${big ? "About " : ""}${kb(size)} of ${kb(stats.max_size)} KB`;
  $("size").parentElement.classList.toggle("over", Boolean(big));
  $("size-meter").max = stats.max_size;
  $("size-meter").high = stats.max_size - 1;
  $("size-meter").value = size;
  $("lines").textContent = (+stats.avg_lines).toFixed(stats.avg_lines < 10 ? 1 : 0);
  const rough = !battery.measured;
  for (const cell of ["CR2032", "CR2016"]) {
    const days = battery.days && battery.days[cell];
    $(`days-${cell}`).textContent = days === undefined ? "–" : (rough ? "~" : "") + formatDays(days);
  }
  $("battery-label").textContent = rough ? "Battery life on the ear, rough guess" : "Battery life on the ear";
  $("battery-note").textContent = battery.error ? `No estimate. ${battery.error}`
    : rough ? "Not fully measured yet, so this can be far off." : `Average current ${battery.avg_ua.toFixed(0)} µA`;
  $("battery-note").title = battery.note || "";
}

function formatDays(days) {
  if (days < 1) return `${Math.max(1, Math.round(days * 24))} h`;
  const text = days < 10 ? days.toFixed(1) : days.toFixed(0);
  return `${text} ${text === "1.0" ? "day" : "days"}`;
}

function say(text, problem = false) {
  $("message").textContent = text;
  $("message").classList.toggle("problem", problem);
  if (problem === false) $("shorten").hidden = true;
}

$("shorten").addEventListener("click", () => {
  inputs.duration.set(clip.tooBig.fits_s);
  updateLimits();
  schedule(0);
});

// Drawing

const pixels = new OffscreenCanvas(SIZE, SIZE);
const pixelContext = pixels.getContext("2d");
const image = pixelContext.createImageData(SIZE, SIZE);
const words = new Uint32Array(image.data.buffer);
let colours = {};

function readColours() {
  const style = getComputedStyle(document.documentElement);
  for (const name of ["silver", "violet", "line", "ink"]) colours[name] = style.getPropertyValue(`--${name}`).trim();
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(colours.silver.slice(i, i + 2), 16));
  colours.white = (255 << 24 | b << 16 | g << 8 | r) >>> 0;
  colours.black = (255 << 24 | 0x22 << 16 | 0x1d << 8 | 0x1b) >>> 0;
}

/** Picks the largest whole number of screen pixels per display pixel that fits. */
function layout() {
  const canvas = $("canvas");
  const ratio = devicePixelRatio || 1;
  const actual = $("actual").checked;
  canvas.classList.toggle("actual", actual);
  if (actual) {
    // Drawn at a whole multiple and scaled down smoothly, so every pixel stays visible.
    canvas.width = canvas.height = SIZE * 4;
    canvas.style.width = canvas.style.height = `${PANEL_MM}mm`;
  } else {
    const width = $("screen").parentElement.clientWidth - 22;
    const height = Math.max(256, innerHeight - 252);
    const factor = Math.max(1, Math.floor(Math.min(width, height) * ratio / SIZE));
    canvas.width = canvas.height = SIZE * factor;
    canvas.style.width = canvas.style.height = `${SIZE * factor / ratio}px`;
  }
  draw();
}

function draw() {
  const canvas = $("canvas");
  const context = canvas.getContext("2d");
  if (!clip) return context.clearRect(0, 0, canvas.width, canvas.height);
  const start = position * FRAME_BYTES;
  for (let i = 0; i < SIZE * SIZE; i++) {
    words[i] = clip.frames[start + (i >> 3)] >> (i & 7) & 1 ? colours.white : colours.black;
  }
  pixelContext.putImageData(image, 0, 0);
  context.imageSmoothingEnabled = false;
  context.drawImage(pixels, 0, 0, canvas.width, canvas.height);
  drawTimeline();
}

/** The table's last entry shows the loop start frame again. */
const frameNumber = () => (position === clip.count ? clip.loop : position);

function drawTimeline() {
  const canvas = $("bars");
  const ratio = devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (canvas.width !== Math.round(width * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  const inset = 8; // half a slider thumb, so that both line up
  const step = (width - 2 * inset) / Math.max(1, clip.count - 1);
  const bar = Math.max(1, Math.min(step * 0.7, 10));
  const current = frameNumber();
  const x = (i) => inset + i * step;
  for (let i = 0; i < clip.count; i++) {
    // The first frame is sent once; in the loop its place is taken by the return update.
    const lines = i === clip.loop && clip.count > 1 ? clip.lines[clip.count] : clip.lines[i];
    const tall = Math.max(1, lines / SIZE * (height - 4));
    context.fillStyle = i < clip.loop ? colours.line : colours.violet;
    context.globalAlpha = i === current ? 1 : 0.55;
    context.fillRect(x(i) - bar / 2, height - tall, bar, tall);
  }
  context.globalAlpha = 1;
  context.fillStyle = colours.ink;
  if (clip.loop > 0) context.fillRect(x(clip.loop) - step / 2, 0, 1, height);
  $("position").value = current;
  const seconds = (frame) => (frame / clip.fps).toFixed(1);
  $("position").setAttribute("aria-valuetext", `${seconds(current)} seconds`);
  $("time").textContent = `${seconds(current)} of ${seconds(clip.count)} s`;
}

let last = 0;
function tick(now) {
  requestAnimationFrame(tick);
  if (!clip || !playing || clip.count < 2) { last = now; return; }
  const period = 1000 / clip.fps;
  // A small allowance keeps 30 fps steady on a 60 Hz screen.
  let steps = Math.floor((now - last + 2) / period);
  if (steps < 1) return;
  last = steps > 30 ? now : last + steps * period;
  for (steps = Math.min(steps, 30); steps > 0; steps--) {
    position = position >= clip.count ? clip.loop + 1 : position + 1;
  }
  draw();
}

function setPlaying(value) {
  playing = value;
  $("play").textContent = playing ? "Pause" : "Play";
}

$("play").addEventListener("click", () => setPlaying(!playing));
$("position").addEventListener("input", (event) => {
  setPlaying(false);
  position = +event.target.value;
  draw();
});
$("actual").addEventListener("change", layout);
addEventListener("resize", layout);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { readColours(); draw(); });

// Drag to move the picture, scroll to zoom

let drag = null;
const screen_ = $("screen");
screen_.addEventListener("pointerdown", (event) => {
  if (!clip || event.button !== 0) return;
  drag = { x: event.clientX, y: event.clientY, cropX: inputs.crop_x.get(), cropY: inputs.crop_y.get() };
  screen_.setPointerCapture(event.pointerId);
  screen_.classList.add("dragging");
});
screen_.addEventListener("pointermove", (event) => {
  if (!drag) return;
  const side = cropSide();
  const size = $("canvas").clientWidth;
  const move = (pixels, full) => (full - side > 1 ? pixels / size * side / (full - side) : 0);
  inputs.crop_x.set(drag.cropX - move(event.clientX - drag.x, source.width));
  inputs.crop_y.set(drag.cropY - move(event.clientY - drag.y, source.height));
  schedule(120);
});
for (const name of ["pointerup", "pointercancel"]) {
  screen_.addEventListener(name, () => { drag = null; screen_.classList.remove("dragging"); });
}
screen_.addEventListener("wheel", (event) => {
  if (!clip || event.ctrlKey) return;
  event.preventDefault();
  inputs.crop_zoom.set(inputs.crop_zoom.get() * (event.deltaY < 0 ? 1.08 : 1 / 1.08));
  schedule(200);
}, { passive: false });

// Loading a video

let cancelLoading = null;

function setLoading(text, fraction) {
  $("loading").hidden = false;
  $("loading-bar").hidden = false;
  $("loading-text").classList.remove("problem");
  $("loading-text").textContent = text;
  if (fraction === null || fraction === undefined) $("loading-bar").removeAttribute("value");
  else $("loading-bar").value = fraction;
}

async function load(work) {
  if (cancelLoading) return;
  $("load").disabled = $("choose").disabled = true;
  $("loading-cancel").hidden = false;
  cancelLoading = () => {};
  try {
    const loaded = await work();
    $("loading").hidden = true;
    if (loaded) useSource(loaded);
  } catch (error) {
    $("loading").hidden = false;
    $("loading-bar").hidden = $("loading-cancel").hidden = true;
    $("loading-text").textContent = error.message;
    $("loading-text").classList.add("problem");
  } finally {
    cancelLoading = null;
    $("load").disabled = $("choose").disabled = false;
  }
}

function useSource(loaded) {
  source = loaded;
  clip = null;
  position = 0;
  say("");
  draw();
  $("player").hidden = true;
  $("source-name").textContent = $("source-name").title = source.name;
  screen_.classList.add("ready");
  for (const group of document.querySelectorAll("fieldset.fields")) group.disabled = false;
  resetFields(CLIP_FIELDS);
  updateLimits();
  inputs.duration.set(10);
  updateLimits();
  schedule(0);
}

function loadFile(file) {
  if (!file) return;
  load(() => new Promise((resolve, reject) => {
    if (file.size > info.max_upload) {
      throw new RequestError(`The file is too big. The limit is ${+(info.max_upload / 2 ** 30).toFixed(1)} GB.`);
    }
    // XMLHttpRequest, because fetch can't report upload progress.
    const upload = new XMLHttpRequest();
    upload.open("POST", "/api/upload");
    upload.setRequestHeader("X-Weartube-Token", TOKEN);
    upload.setRequestHeader("X-File-Name", encodeURIComponent(file.name.slice(0, 80)));
    upload.setRequestHeader("Content-Type", "application/octet-stream");
    upload.responseType = "json";
    upload.upload.onprogress = (event) => setLoading("Loading the file", event.loaded / file.size);
    upload.onload = () => (upload.status === 200 ? resolve(upload.response)
      : reject(new RequestError(upload.response?.error || `The file could not be loaded (${upload.status}).`)));
    upload.onerror = () => reject(new RequestError("The file could not be loaded. Check that Weartube is still running."));
    upload.onabort = () => resolve(null);
    cancelLoading = () => upload.abort();
    setLoading("Loading the file", 0);
    upload.send(file);
  }));
}

$("link-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const url = $("link").value.trim();
  if (!url) return $("link").focus();
  load(async () => {
    setLoading("Downloading", null);
    let job = await post("/api/fetch", { url });
    cancelLoading = () => {
      setLoading("Stopping", null);
      post(`/api/jobs/${job.id}/cancel`, {}).catch(() => {});
    };
    job = await finish(job, (now) => {
      const percent = now.progress === null ? "" : ` ${Math.round(now.progress * 100)}%`;
      setLoading(now.message || `Downloading${percent}`, now.progress);
    });
    return job.result;
  });
});
$("loading-cancel").addEventListener("click", () => cancelLoading && cancelLoading());
$("choose").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", (event) => { loadFile(event.target.files[0]); event.target.value = ""; });
addEventListener("dragover", (event) => { event.preventDefault(); screen_.classList.add("over"); });
addEventListener("dragleave", (event) => { if (!event.relatedTarget) screen_.classList.remove("over"); });
addEventListener("drop", (event) => {
  event.preventDefault();
  screen_.classList.remove("over");
  const file = event.dataTransfer.files[0];
  if (file) return loadFile(file);
  const text = event.dataTransfer.getData("text/uri-list") || event.dataTransfer.getData("text/plain");
  if (text) { $("link").value = text.trim().split("\n")[0]; $("link-form").requestSubmit(); }
});

// Saving and writing

let writing = false;
function setActions(ready) {
  $("save").disabled = !ready;
  $("write").disabled = !ready || writing;
}

function sayAction(text, problem = false) {
  $("action-message").textContent = text;
  $("action-message").classList.toggle("problem", problem);
}

$("save").addEventListener("click", async () => {
  try {
    const response = await request(`/api/clips/${clip.id}/file`);
    const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition"))[1];
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await response.blob());
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    sayAction(`Saved as ${name}`);
  } catch (error) {
    sayAction(error.message, true);
  }
});

$("write").addEventListener("click", async () => {
  writing = true;
  $("write").disabled = true;
  sayAction("Writing to the board. Keep it connected.");
  try {
    await finish(await post("/api/flash", { clip: clip.id }), (now) => {
      if (now.progress !== null) sayAction(`Writing to the board: ${Math.round(now.progress * 100)}%`);
    });
    sayAction("Written to the board.");
  } catch (error) {
    sayAction(`Not written. ${error.message}`, true);
  } finally {
    writing = false;
    $("write").disabled = $("save").disabled;
  }
});

// Start

buildControls(CLIP_FIELDS, $("clip-controls"));
buildControls(PICTURE_FIELDS, $("picture-controls"));
resetFields(CLIP_FIELDS);
resetFields(PICTURE_FIELDS);
readColours();
setPlaying(playing);
layout();
requestAnimationFrame(tick);
request("/api/info").then((r) => r.json()).then((value) => { info = value; }).catch((error) => say(error.message, true));
