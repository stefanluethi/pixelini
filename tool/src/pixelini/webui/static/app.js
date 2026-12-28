// The page: the show and its clips. Games, settings and firmware are in device-page.js.
import { LOOK, SIZE, clamp, cropSquare, scaleSquare, toMono } from "./convert.js";
import { MAX_FRAMES, WEARABLE_CAPACITY, batteryDays, planClip, writeClip } from "./clip.js";
import { TICKS_PER_S, openFile, sampleEye, toolSource } from "./media.js";
import { $, ask, buttons, escape, icon, paint, pause, status } from "./page.js";
import { connect, deviceViews, link, whenLinkChanges } from "./device-page.js";
import { tool } from "./tool.js";
import * as store from "./store.js";

const HOLDS = [0.5, 1, 2, 3, 4, 5, 7, 10, 15, 20, 30, 60, 120, 300, 600];
const SPEEDS = [1, 0.75, 0.5, 0.25];
const MIN_LENGTH = 0.2, MAX_LENGTH = 60, FIRST_LENGTH = 8;
const POWER = { sleep_ua: 7.3, update_uc: 0.1, line_uc: 0.19 };  // the same as power_model.json, checked by a test
const CR2032_MAH = 220;

// ---- The show

const all = { fps: 10, skip: 0, loopFrom: null };  // loopFrom: id of the clip where the show starts again
const items = [];
let selected = null, busy = false, toolInfo = null;

function makeItem(source, more = {}) {
  return {
    id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`, name: source.name, source,
    start: 0, end: Math.min(FIRST_LENGTH, source.duration), speed: 1, hold: 3, look: { ...LOOK },
    full: new Map(), near: null, strip: new Map(), mono: new Map(), ...more,
  };
}
const isPicture = (item) => item.source.kind === "picture";
const seconds = (item) => (isPicture(item) ? item.hold : (item.end - item.start) / item.speed);
/** Pictures alone need no frames in between; the device then sleeps in longer steps. */
const showFps = () => (items.some((i) => !isPicture(i)) ? all.fps : items.every((i) => Number.isInteger(i.hold)) ? 1 : 2);
const frameCount = (item, fps) => Math.max(1, Math.round(seconds(item) * fps));
const tickOf = (item, i, fps) => (isPicture(item) ? 0
  : clamp(Math.round((item.start + i / fps * item.speed) * TICKS_PER_S), 0, Math.max(0, Math.ceil(item.source.duration * TICKS_PER_S) - 1)));
const capacity = () => link.device?.info.capacity ?? toolInfo?.max_size ?? WEARABLE_CAPACITY;

// ---- Grey frames: read in the background, first of the whole picture, then sharper ones of a zoomed part

const wholeArea = (source) => ({ x: 0, y: 0, w: source.width, h: source.height });
const inside = (area, square) => square.x >= area.x - 0.01 && square.y >= area.y - 0.01
  && square.x + square.side <= area.x + area.w + 0.01 && square.y + square.side <= area.y + area.h + 0.01;

function wantedTicks(item) {
  const fps = showFps(), ticks = new Set();
  if (isPicture(item)) ticks.add(0);
  else for (let i = 0; i < frameCount(item, fps); i++) ticks.add(tickOf(item, i, fps));
  return [...ticks].sort((a, b) => a - b);
}
function nearArea(item) {
  const { width, height } = item.source, square = cropSquare(width, height, item.look);
  if (item.look.zoom <= 1.5) return null;
  if (item.near && inside(item.near.area, square) && item.near.area.w < square.side * 2.2) return item.near.area;
  const w = Math.min(width, square.side * 1.5), h = Math.min(height, square.side * 1.5);
  return { x: clamp(square.x - (w - square.side) / 2, 0, width - w), y: clamp(square.y - (h - square.side) / 2, 0, height - h), w, h };
}
/** The next frames to read for an item, or null if it has all of them. */
function missing(item) {
  const ticks = wantedTicks(item), full = ticks.filter((t) => !item.full.has(t));
  if (full.length) return { ticks: full, area: wholeArea(item.source), into: item.full };
  const area = nearArea(item);
  if (!area) return null;
  if (item.near?.area !== area) item.near = { area, frames: new Map() };
  const near = ticks.filter((t) => !item.near.frames.has(t));
  return near.length ? { ticks: near, area, into: item.near.frames } : null;
}
function frameOf(item, tick) {
  const square = cropSquare(item.source.width, item.source.height, item.look);
  const sharp = item.look.zoom > 1.5 && item.near && inside(item.near.area, square) && item.near.frames.get(tick);
  if (sharp) return sharp;
  if (item.full.has(tick)) return item.full.get(tick);
  let best = null, distance = Infinity;        // until it is read: the closest one
  for (const [t, frame] of item.full) if (Math.abs(t - tick) < distance) { best = frame; distance = Math.abs(t - tick); }
  return best;
}
const BLANK = new Uint32Array(SIZE * 4).fill(0xffffffff);
function monoOf(item, tick) {
  const frame = frameOf(item, tick);
  if (!frame) return BLANK;
  if (!item.mono.has(frame)) item.mono.set(frame, monoFrame(item, frame, SIZE));
  return item.mono.get(frame);
}
const monoFrame = (item, frame, n) => toMono(scaleSquare(frame, cropSquare(item.source.width, item.source.height, item.look), n), item.look, n);

let reading = false;
async function readFrames() {
  if (reading) return;
  reading = true;
  let shown = performance.now();
  try {
    for (;;) {
      const item = [selected, ...items].find((i) => i && !i.broken && items.includes(i) && missing(i));
      if (!item) break;
      const { ticks, area, into } = missing(item), rate = showFps() / item.speed;
      const batch = ticks.slice(0, 24);
      try {
        await item.source.read(batch, rate, area, (tick, frame) => into.set(tick, frame));
        for (const t of batch) if (!into.has(t)) into.set(t, into.get([...into.keys()].at(-1)) ?? emptyFrame(area));
      } catch (error) {
        item.broken = true;
        status(`${item.name} can't be read to its end. Choose another part of it or remove it. ${tool ? error.message : ""}`, true);
      }
      progress();
      if (performance.now() - shown > 700) { shown = performance.now(); await build(); }
      await pause(0);
    }
  } finally {
    reading = false;
  }
  for (const item of items) prune(item);
  progress();
  await build();
  thumbs();
}
const emptyFrame = (area) => ({ x: area.x, y: area.y, scale: 1 / area.w, w: 1, h: Math.max(1, Math.round(area.h / area.w)), data: new Uint8Array(Math.max(1, Math.round(area.h / area.w))).fill(255) });
function prune(item) {
  const wanted = new Set(wantedTicks(item));
  if (item.full.size > 2 * wanted.size + 300) for (const t of item.full.keys()) if (!wanted.has(t)) item.full.delete(t);
}
function readPart() {
  let want = 0, have = 0;
  for (const item of items) {
    const ticks = wantedTicks(item), near = nearArea(item);
    want += ticks.length;
    have += ticks.filter((t) => item.full.has(t) && (!near || (item.near?.area === near && item.near.frames.has(t)))).length;
  }
  return want ? have / want : 1;
}
let complete = false;
function progress() {
  const part = readPart();
  complete = part === 1 && items.every((i) => !i.broken);
  for (const b of document.querySelectorAll("[data-send]")) if (!busy && !b.dataset.said) b.textContent = part < 1 ? `Reading ${Math.floor(part * 100)}%` : sendText();
  facts();
}

// ---- The finished clip

let plan = null, owner = [], first = new Map(), generation = 0;
async function build() {
  const mine = ++generation, fps = showFps(), frames = [], owners = [], starts = new Map();
  let slice = performance.now();
  for (const item of [...items]) {
    starts.set(item.id, frames.length);
    const count = frameCount(item, fps);
    for (let i = 0; i < count && frames.length < MAX_FRAMES; i++) {
      frames.push(monoOf(item, tickOf(item, i, fps)));
      owners.push(item);
      if (performance.now() - slice > 14) {      // keeps the page alive on slow phones
        await pause(0);
        if (mine !== generation) return;
        slice = performance.now();
      }
    }
  }
  const before = plan && owner[pos] ? { item: owner[pos], part: (pos - first.get(owner[pos].id)) / plan.fps } : null;
  plan = frames.length ? { ...planClip(frames, fps, starts.get(all.loopFrom) ?? 0, all.skip), fps } : null;
  owner = owners;
  first = starts;
  if (before && first.has(before.item.id)) {     // stays at the same place of the same clip
    pos = first.get(before.item.id) + Math.min(frameCount(before.item, fps) - 1, Math.round(before.part * fps));
  }
  pos = clamp(pos, 0, Math.max(0, frames.length - 1));
  $("pos").max = Math.max(0, frames.length - 1);
  facts();
  draw();
}

let timer = 0;
/** After any change: shows the current frame at once and the rest a moment later. */
function changed(item, look = false) {
  if (item) item.broken = false;
  if (item && look) {
    item.mono.clear();
    if (owner[pos] === item && !busy) paint($("lcd"), monoOf(item, tickOf(item, pos - first.get(item.id), plan.fps)));
  }
  generation++;
  clearTimeout(timer);
  timer = setTimeout(async () => { save(); progress(); await build(); thumbs(); readFrames(); }, 180);
}

// ---- Player

let pos = 0, playing = !matchMedia("(prefers-reduced-motion: reduce)").matches, last = 0;
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
function draw() {
  if (busy) return;
  if (plan) paint($("lcd"), plan.screens[pos]); else paint($("lcd"), BLANK, SIZE, () => false);
  $("pos").value = pos;
  $("time").textContent = plan ? `${clock(pos / plan.fps)} / ${clock(plan.seconds)}` : "0:00";
}
function tick(now) {
  if (plan && playing && !busy && !document.hidden) {
    const period = 1000 / plan.fps;
    if (now - last >= period) {
      last = now - last > 5 * period ? now : last + period;
      pos = pos + 1 < plan.screens.length ? pos + 1 : plan.loopStart;
      draw();
    }
  }
  requestAnimationFrame(tick);
}
function setPlaying(on) {
  playing = on;
  $("play").innerHTML = icon(on ? "pause" : "play");
  $("play").setAttribute("aria-label", on ? "Pause" : "Play");
}
$("play").onclick = () => setPlaying(!playing);
$("pos").oninput = (event) => { setPlaying(false); pos = +event.target.value; draw(); };
function fit() {       // a whole number of screen pixels for each pixel of the display, so nothing blurs
  const ratio = devicePixelRatio || 1, room = Math.min(document.documentElement.clientWidth - 24, 520, Math.max(256, innerHeight * 0.55));
  $("lcd").style.width = $("lcd").style.height = `${Math.max(1, Math.floor(room * ratio / SIZE)) * SIZE / ratio}px`;
}
addEventListener("resize", fit);

// ---- Crop with the fingers

const fingers = new Map();
$("crop").innerHTML = icon("crop");
$("crop").onclick = () => {
  const on = $("glass").classList.toggle("crop");
  $("crop").setAttribute("aria-pressed", on);
  if (on && selected && owner[pos] !== selected) { pos = first.get(selected.id) ?? 0; draw(); }
};
$("glass").onpointerdown = (event) => {
  if (!$("glass").classList.contains("crop")) return;
  $("glass").setPointerCapture(event.pointerId);
  fingers.set(event.pointerId, event);
};
$("glass").onpointermove = (event) => {
  const before = fingers.get(event.pointerId);
  if (!before || !selected) return;
  const { look, source } = selected, { side } = cropSquare(source.width, source.height, look);
  const other = [...fingers.values()].find((f) => f.pointerId !== event.pointerId);
  if (other) {
    const distance = (f) => Math.hypot(f.clientX - other.clientX, f.clientY - other.clientY);
    look.zoom = clamp(look.zoom * distance(event) / Math.max(1, distance(before)), 1, 8);
  } else {
    const scale = side / $("glass").clientWidth, x = side / 2 / source.width, y = side / 2 / source.height;
    look.cx = clamp(look.cx - (event.clientX - before.clientX) * scale / source.width, x, 1 - x);
    look.cy = clamp(look.cy - (event.clientY - before.clientY) * scale / source.height, y, 1 - y);
  }
  fingers.set(event.pointerId, event);
  changed(selected, true);
};
$("glass").onpointerup = $("glass").onpointercancel = (event) => { if (fingers.delete(event.pointerId)) itemPanel(); };

// ---- The row of clips

const lengthText = (item) => { const s = seconds(item); return s >= 60 ? clock(s) : `${+s.toFixed(1)} s`; };
function reel() {
  $("reel").innerHTML = items.map((i) => `<button type="button" data-id="${i.id}" aria-pressed="${i === selected}" aria-label="${escape(i.name)}, ${i.source.kind}"><canvas width="64" height="64"></canvas><span></span></button>`).join("")
    + `<button type="button" class="add" id="add">${icon("plus", 3)}<span>Add</span></button>`;
  thumbs();
}
function thumbs() {
  for (const button of $("reel").querySelectorAll("[data-id]")) {
    const item = items.find((i) => i.id === button.dataset.id);
    if (!item) continue;
    const frame = frameOf(item, tickOf(item, 0, showFps()));
    if (frame) paint(button.querySelector("canvas"), monoFrame(item, frame, 64), 64);
    button.querySelector("span").textContent = lengthText(item);
  }
  strip();
}
$("reel").onclick = (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.id === "add") add(); else select(items.find((i) => i.id === button.dataset.id));
};
function select(item) {
  selected = item ?? null;
  pos = first.get(item?.id) ?? 0;
  reel();
  itemPanel();
  draw();
}

// ---- Settings of the chosen clip

const signed = (v) => (v > 0 ? "+" : "") + Math.round(v * 100), times = (v) => `${v.toFixed(2)}×`, percent = (v) => `${Math.round(v * 100)}%`;
const SLIDERS = {
  brightness: ["Brightness", -1, 1, 0.02, signed], contrast: ["Contrast", 0, 4, 0.05, times],
  gamma: ["Midtones", 0.2, 3, 0.05, times], sharpness: ["Sharpness", 0, 5, 0.1, (v) => v.toFixed(1)],
  zoom: ["Zoom", 1, 8, 0.05, times], cx: ["Left or right", 0, 1, 0.01, percent], cy: ["Up or down", 0, 1, 0.01, percent],
};
const SHADINGS = [["bayer4", "Fine pattern"], ["bayer8", "Smooth pattern"], ["floyd", "Scattered dots"], ["threshold", "None"]];
const slider = (id, label, value, min, max, step, text, hint = "") => `<div class="row"><label for="${id}">${label}</label><output id="${id}-out">${text(value)}</output>
  <input id="${id}" type="range" min="${min}" max="${max}" step="${step}" value="${value}">${hint && `<small>${hint}</small>`}</div>`;
let moreOpen = false;
function itemPanel() {
  const item = selected, box = $("item");
  if (!item) {
    box.innerHTML = "<h2>The show is empty</h2><p>Add videos and pictures. They play one after the other and then start again.</p>";
    return;
  }
  const at = items.indexOf(item), look = (key) => { const [label, min, max, step, text] = SLIDERS[key]; return slider(`look-${key}`, label, item.look[key], min, max, step, text); };
  const { duration } = item.source;
  box.innerHTML = `<div class="head"><h2>${escape(item.name)}</h2>
      <button class="icon" type="button" data-do="left" aria-label="Move earlier" ${at ? "" : "disabled"}>${icon("left")}</button>
      <button class="icon" type="button" data-do="right" aria-label="Move later" ${at < items.length - 1 ? "" : "disabled"}>${icon("right")}</button>
      <button class="icon" type="button" data-do="remove" aria-label="Remove">${icon("remove")}</button></div>
    ${isPicture(item)
      ? `<div class="row"><span>Show for</span><span class="step"><button class="icon" type="button" data-do="less" aria-label="Shorter">–</button><output id="hold">${lengthText(item)}</output><button class="icon" type="button" data-do="more" aria-label="Longer">+</button></span></div>`
      : `<div class="row"><span>Snippet</span><output>of ${clock(duration)}</output>
          <div class="trim"><canvas id="strip" width="288" height="32"></canvas><i id="cut-start"></i><i id="cut-end"></i>
          <input id="trim-start" type="range" aria-label="Snippet start" min="0" max="${duration}" step="any">
          <input id="trim-end" type="range" aria-label="Snippet end" min="0" max="${duration}" step="any"></div>
          <div class="pair"><label>Start <input id="number-start" type="number" inputmode="decimal" min="0" max="${duration}" step="0.1"> s</label>
          <label>Length <input id="number-length" type="number" inputmode="decimal" min="${MIN_LENGTH}" max="${MAX_LENGTH}" step="0.1"> s</label></div></div>
        <div class="row"><span>Speed</span><span class="pick">${SPEEDS.map((v) => `<button type="button" data-speed="${v}" aria-pressed="${v === item.speed}">${percent(v)}</button>`).join("")}</span></div>`}
    ${look("brightness")}${look("contrast")}
    <div class="row"><label for="look-dither">Shading</label><select id="look-dither">${SHADINGS.map(([v, text]) => `<option value="${v}" ${v === item.look.dither ? "selected" : ""}>${text}</option>`).join("")}</select></div>
    <div class="row"><label for="look-invert">Swap black and white</label><input class="check" id="look-invert" type="checkbox" ${item.look.invert ? "checked" : ""}></div>
    <details id="more" ${moreOpen ? "open" : ""}><summary>More picture settings</summary>${["gamma", "sharpness", "zoom", "cx", "cy"].map(look).join("")}</details>
    <div class="pick"><button type="button" data-do="copy" ${items.length > 1 ? "" : "disabled"}>Use this look for all</button><button type="button" data-do="reset">Reset look</button></div>`;
  $("more").ontoggle = (event) => { moreOpen = event.target.open; };
  strip();
  readStrip(item);
}
const STRIP = 9;
async function readStrip(item) {         // small pictures of the whole video behind the snippet's handles
  if (isPicture(item) || item.strip.size) return;
  const ticks = Array.from({ length: STRIP }, (_, i) => Math.floor((i + 0.5) / STRIP * item.source.duration * TICKS_PER_S));
  try { await item.source.read([...new Set(ticks)], STRIP / item.source.duration, wholeArea(item.source), (t, frame) => item.strip.set(t, frame)); } catch { return; }
  strip();
}
function strip() {
  const item = selected, canvas = $("strip");
  if (!item || !canvas || isPicture(item)) return;
  const cell = document.createElement("canvas"), context = canvas.getContext("2d");
  cell.width = cell.height = 32;
  [...item.strip.values()].forEach((frame, i) => { paint(cell, monoFrame(item, frame, 32), 32); context.drawImage(cell, i * 32, 0); });
  trimmed();
}
function trimmed() {
  const { start, end, source: { duration } } = selected;
  $("trim-start").value = start;
  $("trim-end").value = end;
  for (const [id, value] of [["number-start", start], ["number-length", end - start]]) if (document.activeElement !== $(id)) $(id).value = value.toFixed(1);
  $("cut-start").style.cssText = `left:0;width:${start / duration * 100}%`;
  $("cut-end").style.cssText = `right:0;width:${(1 - end / duration) * 100}%`;
}
function trim(id, value) {
  const item = selected, { duration } = item.source, shortest = Math.min(MIN_LENGTH, duration);
  if (!Number.isFinite(value)) return;
  if (id === "number-start") {           // moves the snippet, keeps its length
    const length = item.end - item.start;
    item.start = clamp(value, 0, duration - shortest);
    item.end = Math.min(duration, item.start + length);
  } else if (id === "number-length") item.end = clamp(item.start + value, item.start + shortest, Math.min(duration, item.start + MAX_LENGTH));
  else if (id === "trim-start") {
    item.start = clamp(value, 0, duration - shortest);
    item.end = clamp(item.end, item.start + shortest, item.start + MAX_LENGTH);
  } else {
    item.end = clamp(value, shortest, duration);
    item.start = clamp(item.start, item.end - MAX_LENGTH, item.end - shortest);
  }
  item.start = Math.max(0, item.start);
  trimmed();
  changed(item);
}
$("item").oninput = ({ target }) => {
  if (/^(trim|number)-/.test(target.id)) return trim(target.id, target.valueAsNumber);
  if (!target.id.startsWith("look-")) return;
  const key = target.id.slice(5), known = SLIDERS[key];
  selected.look[key] = known ? +target.value : key === "invert" ? target.checked : target.value;
  if (known) $(`${target.id}-out`).textContent = known[4](selected.look[key]);
  changed(selected, true);
};
$("item").onclick = async ({ target }) => {
  const button = target.closest("button"), item = selected;
  if (!button) return;
  if (button.dataset.speed) {
    item.speed = +button.dataset.speed;
    for (const other of $("item").querySelectorAll("[data-speed]")) other.setAttribute("aria-pressed", other === button);
    return changed(item);
  }
  const at = items.indexOf(item), what = button.dataset.do;
  if (what === "less" || what === "more") {
    item.hold = HOLDS[clamp(HOLDS.indexOf(item.hold) + (what === "more" ? 1 : -1), 0, HOLDS.length - 1)];
    $("hold").textContent = lengthText(item);
    return changed(item);
  }
  if (what === "left" || what === "right") {
    const to = at + (what === "left" ? -1 : 1);
    [items[at], items[to]] = [items[to], items[at]];
  }
  if (what === "remove") remove(item);
  if (what === "reset") { item.look = { ...LOOK }; item.mono.clear(); }
  if (what === "copy") {
    for (const other of items) {
      const { zoom, cx, cy } = other.look;
      other.look = { ...item.look, zoom, cx, cy };
      other.mono.clear();
    }
  }
  await refresh(items.includes(item) ? item : items[Math.min(at, items.length - 1)]);
};
function remove(item) {
  items.splice(items.indexOf(item), 1);
  item.source.close?.();
  if (all.loopFrom === item.id) all.loopFrom = null;
  if (item.stored) store.dropFile(item.id);
}
async function refresh(item) {           // after the list has changed
  save();
  progress();
  wholePanel();
  await build();
  select(item);
  readFrames();
}

// ---- Settings of the whole show

function wholePanel() {
  const videos = items.some((i) => !isPicture(i));
  $("whole").innerHTML = `<h2>Whole show</h2>
    ${videos ? slider("fps", "Frames per second", all.fps, 1, 30, 1, String) : ""}
    ${slider("skip", "Skip small changes", all.skip, 0, 32, 1, skipText, "Saves space and battery, but leaves some specks.")}
    ${items.length > 1 ? `<div class="row"><label for="loop">Start again from</label><select id="loop">${items.map((i, n) => `<option value="${i.id}" ${i.id === all.loopFrom ? "selected" : ""}>${n + 1}: ${escape(i.name.length > 14 ? `${i.name.slice(0, 13)}…` : i.name)}</option>`).join("")}</select><small id="loop-hint"></small></div>` : ""}
    <div class="row"><span id="room-label">Space</span><output id="room"></output></div>
    <div class="meter" id="meter" role="meter" aria-labelledby="room-label" aria-valuemin="0" aria-valuemax="100"><i></i></div>
    <p id="advice" role="status"></p>
    <div class="facts"><p><b id="fact-time"></b>long</p><p><b id="fact-lines"></b>of 128 lines redrawn per frame</p><p><b id="fact-days"></b>days on a new CR2032, estimated</p></div>
    <div class="pick gap"><button type="button" id="save">Save as file</button></div>`;
  $("save").onclick = download;
  facts();
}
const skipText = (v) => (+v ? `${v} pixels` : "off");
$("whole").oninput = ({ target }) => {
  if (target.id === "fps") { all.fps = +target.value; $("fps-out").textContent = target.value; }
  if (target.id === "skip") { all.skip = +target.value; $("skip-out").textContent = skipText(target.value); }
  if (target.id === "loop") all.loopFrom = target.value === items[0].id ? null : target.value;
  changed();
};
function facts() {
  if (!$("room")) return;
  const room = capacity(), part = plan ? plan.size / room : 0, over = part > 1;
  $("room").textContent = plan ? `${Math.ceil(plan.size / 1024)} of ${Math.floor(room / 1024)} KB` : "empty";
  $("meter").classList.toggle("over", over);
  $("meter").setAttribute("aria-valuenow", Math.round(Math.min(1, part) * 100));
  $("meter").firstElementChild.style.width = `${Math.min(1, part) * 100}%`;
  $("advice").textContent = over ? "Too big to send. Shorten a snippet, lower the frames per second or skip small changes." : "";
  $("fact-time").textContent = plan ? (plan.seconds >= 60 ? clock(plan.seconds) : `${+plan.seconds.toFixed(1)} s`) : "–";
  $("fact-lines").textContent = plan ? Math.round(plan.linesPerFrame) : "–";
  $("fact-days").textContent = plan ? Math.round(batteryDays(plan, POWER, CR2032_MAH)) : "–";
  const from = items.findIndex((i) => i.id === all.loopFrom);
  if ($("loop-hint")) $("loop-hint").textContent = from > 0 ? `${from === 1 ? "The first clip plays" : `The first ${from} clips play`} only once.` : "";
  const ready = plan && complete && !over && !busy;
  $("save").disabled = !ready;
  for (const b of document.querySelectorAll("[data-send]")) b.disabled = !ready;
}
function download() {
  const anchor = document.createElement("a"), url = URL.createObjectURL(new Blob([writeClip(plan)]));
  anchor.href = url;
  anchor.download = `${(items[0].name.replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "") || "show").slice(0, 60)}.wtv`;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// ---- Adding files and links

async function add() {
  if (!tool) return $("file").click();
  const answer = ask("Add", `<button type="button" class="main" id="choose">Choose files</button>
    <label for="url">or paste a YouTube link</label><form class="link" id="url-form"><input id="url" type="text" inputmode="url" autocomplete="off" spellcheck="false"><button>Load</button></form>
    ${buttons(["cancel", "Cancel"]).replace('class="main"', "")}`);
  $("choose").onclick = () => { $("dialog").close(); $("file").click(); };
  $("url-form").onsubmit = (event) => { event.preventDefault(); $("dialog").close(`url ${$("url").value.trim()}`); };
  const url = (await answer)?.match(/^url (.+)/)?.[1];
  if (!url) return;
  const stop = new AbortController();
  const show = (part) => status(`Downloading${part === null ? "" : ` ${Math.round(part * 100)}%`}`, false, () => stop.abort());
  show(null);
  try {
    const info = await tool.download(url, show, stop.signal);
    status("");
    if (info) await insert([makeItem(toolSource(info, tool))]);
  } catch (error) { status(error.message, true); }
}
async function addFiles(files) {
  const added = [], failed = [];
  for (const file of files) {
    status(`Opening ${file.name}`);
    try {
      const item = makeItem(await openFile(file, tool));
      if (!tool) { item.stored = true; store.saveFile(item.id, file); }
      added.push(item);
    } catch (error) { failed.push(tool ? `${file.name}: ${error.message}` : file.name); }
  }
  status(!failed.length ? "" : tool ? failed.join(" ") : `This browser can't read ${failed.join(", ")}. Try a JPEG, PNG or MP4.`, true);
  if (!failed.length) status("");
  if (added.length) await insert(added);
}
async function insert(added) {
  const sample = items.find((i) => i.sample);
  if (sample) remove(sample);
  items.push(...added);
  await refresh(added[0]);
}
$("file").onchange = ({ target }) => { const files = [...target.files]; target.value = ""; addFiles(files); };
addEventListener("dragover", (event) => { event.preventDefault(); document.body.classList.add("drop"); });
addEventListener("dragleave", (event) => { if (!event.relatedTarget) document.body.classList.remove("drop"); });
addEventListener("drop", (event) => {
  event.preventDefault();
  document.body.classList.remove("drop");
  const files = [...event.dataTransfer.files].filter((f) => /^(image|video)\//.test(f.type) || /\.mkv$/i.test(f.name));
  if (files.length) addFiles(files);
});

// ---- Sending

const sendText = () => (tool && !link.device ? "Write to board" : "Send to Pixelini");
/** The display's lines in the order in which an old home computer loaded its pictures. */
const LOAD_RANK = new Uint8Array(SIZE);
for (let i = 0; i < SIZE; i++) LOAD_RANK[(i >> 6) * 64 + (i & 7) * 8 + ((i >> 3) & 7)] = i;

function sending(part, text) {
  if (plan) paint($("lcd"), plan.screens[0], SIZE, (y) => LOAD_RANK[y] < part * SIZE);
  for (const b of document.querySelectorAll("[data-send]")) b.textContent = text ?? `Sending ${Math.round(part * 100)}%`;
}
/** Runs `work` while the page is locked and the phone's screen stays on. */
async function exclusively(work) {
  busy = true;
  facts();
  const lock = await navigator.wakeLock?.request("screen").catch(() => null);
  try { return await work(); } finally {
    lock?.release().catch(() => {});
    busy = false;
    last = performance.now();
    progress();
    draw();
  }
}
const canSend = () => plan && complete && plan.size <= capacity();
const sendPlan = (onProgress) => link.device.sendClip(plan.size, (rotated) => writeClip(plan, rotated), onProgress);
async function send() {
  if (busy) return;
  if (!link.device && !tool && !(await connect())) return;
  if (!canSend()) return facts();         // the connected device may hold less
  location.hash = "show";
  scrollTo({ top: 0 });
  status("");
  try {
    await exclusively(async () => {
      sending(0);
      if (link.device) await sendPlan(sending);
      else await tool.write(writeClip(plan), (part) => (part === null ? sending(0, "Writing") : sending(part)));
    });
  } catch (error) { return status(error.message, true); }
  for (const b of document.querySelectorAll("[data-send]")) {
    b.dataset.said = "1";
    b.textContent = "Sent";
    setTimeout(() => { delete b.dataset.said; progress(); }, 2500);
  }
}
for (const b of document.querySelectorAll("[data-send]")) b.onclick = send;
addEventListener("beforeunload", (event) => { if (busy) event.preventDefault(); });

// ---- Views

$("nav").innerHTML = [["show", "Show"], ["games", "Games"], ["device", "Device"]].map(([id, text]) => `<a href="#${id}">${icon(id)}${text}</a>`).join("");
function view() {
  const wanted = location.hash.slice(1), now = ["show", "games", "device"].includes(wanted) ? wanted : "show";
  for (const id of ["show", "games", "device"]) $(id).hidden = id !== now;
  for (const a of $("nav").children) if (a.hash === `#${now}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  document.querySelector(".dock .send").hidden = now !== "show";
  scrollTo(0, 0);
}
addEventListener("hashchange", view);

// ---- Start

const save = () => {
  if (tool) return;
  store.saveState({ all, items: items.filter((i) => i.stored).map(({ id, name, start, end, speed, hold, look }) => ({ id, name, start, end, speed, hold, look })) });
};
async function restore() {
  if (tool) return;
  const state = await store.loadState();
  if (!state?.items) return;
  Object.assign(all, state.all);
  for (const saved of state.items) {
    const file = await store.loadFile(saved.id);
    if (!file) continue;
    try { items.push(makeItem(await openFile(file, null), { ...saved, look: { ...LOOK, ...saved.look }, stored: true })); } catch { store.dropFile(saved.id); }
  }
  if (!items.some((i) => i.id === all.loopFrom)) all.loopFrom = null;
}
async function start() {
  fit();
  setPlaying(playing);
  view();
  draw();
  deviceViews({ exclusively, canSend, sendPlan, isBusy: () => busy });
  whenLinkChanges(() => { progress(); });
  if (tool) toolInfo = await tool.info().catch(() => null);
  await restore();
  if (!items.length) items.push(makeItem(sampleEye(), { sample: true }));
  requestAnimationFrame(tick);
  await refresh(items[0]);
  if (!tool && "serviceWorker" in navigator && isSecureContext) navigator.serviceWorker.register("sw.js").catch(() => {});
}
start();
