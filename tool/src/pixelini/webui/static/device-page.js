// Connecting, and the views for games, settings and firmware.
import { LOOK, toMono } from "./convert.js";
import { DeviceError, Pixelini, supported } from "./device.js";
import { $, ask, buttons, escape, paint, status } from "./page.js";
import { tool } from "./tool.js";

export const link = { device: null };
const listeners = [];
export const whenLinkChanges = (listener) => listeners.push(listener);
let page = null, latest = null;     // latest: the newest released firmware, null if unknown
function linkChanged() {
  $("link").textContent = link.device ? "Disconnect" : "Connect";
  games();
  device();
  for (const listener of listeners) listener();
}

// ---- Connecting

const BLUEFY = "https://apps.apple.com/app/id1492822055";
const isApple = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
async function explainBrowser() {
  await ask("This browser has no Bluetooth", isApple()
    ? `<p>Safari and Chrome on the iPhone can't reach Bluetooth devices. The free app Bluefy can.</p>
       <p>Install <a href="${BLUEFY}" target="_blank" rel="noopener">Bluefy</a>, then open this page in it:</p><p>${escape(location.host + location.pathname)}</p>${buttons(["ok", "OK"])}`
    : `<p>Open this page in Chrome or Edge, on an Android phone or a computer.</p>${tool ? "<p>A board on the cable works without Bluetooth.</p>" : ""}${buttons(["ok", "OK"])}`);
}
/** Lets the user connect. True if a device is connected afterwards. */
export async function connect() {
  if (link.device) return true;
  if (!supported()) { await explainBrowser(); return false; }
  const answer = await ask("Connect", `<p>Hold both buttons on your Pixelini until the arrow appears.</p><p>Then choose it in the browser's list.</p>${buttons(["connect", "Connect"], ["cancel", "Cancel"])}`);
  if (answer !== "connect") return false;
  status("Connecting");
  try {
    link.device = await Pixelini.choose(() => {
      link.device = null;
      linkChanged();
      if (!page.isBusy()) status("Pixelini disconnected.", true);
    });
    status("");
  } catch (error) { report(error); }
  if (link.device) { linkChanged(); findFirmware(); }
  return !!link.device;
}
function report(error) {
  if (!(error instanceof DeviceError)) console.error(error);
  status(error instanceof DeviceError ? error.message : "Something went wrong. Connect again and retry.", true);
}
$("link").onclick = () => {
  if (page.isBusy()) return;
  if (!link.device) return connect();
  link.device.close();
  link.device = null;
  linkChanged();
};
async function change(settings) {
  try { await link.device.saveSettings(settings); status("Saved on your Pixelini."); setTimeout(() => { if ($("status-text").textContent.startsWith("Saved")) status(""); }, 2000); } catch (error) { report(error); }
  games();
  device();
}

// ---- Games. The order is the number in the firmware, so it must not change.

const GAMES = [
  { name: "Falling blocks", text: "Tilt to move, press to turn and drop.", art(c) {
    const block = (x, y, grey) => { c.fillStyle = "#000"; c.fillRect(x * 8, y * 8, 8, 8); c.fillStyle = grey; c.fillRect(x * 8 + 1, y * 8 + 1, 6, 6); };
    for (const [x, y] of [[3, 1], [4, 1], [5, 1], [4, 2]]) block(x, y, "#fff");
    for (const [x, y] of [[0, 7], [1, 7], [2, 7], [3, 7], [5, 7], [6, 7], [7, 7], [0, 6], [1, 6]]) block(x, y, "#888");
    for (const [x, y] of [[2, 6], [3, 6], [6, 6], [7, 6], [7, 5], [7, 4]]) block(x, y, "#000");
  } },
  { name: "Sand", text: "Tilt to pour the grains.", art(c) {
    c.fillStyle = "#777"; c.beginPath(); c.moveTo(0, 64); c.lineTo(0, 52); c.lineTo(30, 30); c.lineTo(64, 56); c.lineTo(64, 64); c.fill();
    c.fillStyle = "#000"; for (let i = 0; i < 26; i++) c.fillRect(29 + (i * 7) % 4, Math.floor(i * 1.2), 1, 1);
  } },
  { name: "Snow globe", text: "Shake it and watch the snow settle.", art(c) {
    c.fillStyle = "#222"; c.beginPath(); c.arc(32, 28, 24, 0, 7); c.fill();
    c.fillStyle = "#fff"; c.fillRect(12, 40, 40, 6); c.beginPath(); c.moveTo(32, 16); c.lineTo(42, 40); c.lineTo(22, 40); c.fill();
    for (let i = 0; i < 22; i++) c.fillRect(13 + (i * 17) % 38, 10 + (i * 11) % 29, 2, 2);
    c.fillStyle = "#000"; c.fillRect(14, 50, 36, 9);
  } },
  { name: "Flock", text: "Birds that follow each other.", art(c) {
    c.fillStyle = "#000";
    for (let i = 0; i < 13; i++) { const x = 8 + (i * 23) % 48, y = 8 + (i * 13) % 46; c.beginPath(); c.moveTo(x + 7, y); c.lineTo(x, y + 6); c.lineTo(x + 2, y + 1); c.fill(); }
  } },
  { name: "Fish tank", text: "Press to feed the fish.", art(c) {
    c.fillStyle = "#ddd"; c.fillRect(0, 0, 64, 64); c.fillStyle = "#555"; c.fillRect(0, 56, 64, 8);
    for (const [x, y, r] of [[38, 20, 13], [24, 42, 9]]) {
      c.fillStyle = "#000"; c.beginPath(); c.ellipse(x, y, r, r * 0.6, 0, 0, 7); c.fill();
      c.beginPath(); c.moveTo(x - r + 2, y); c.lineTo(x - r - 6, y - 6); c.lineTo(x - r - 6, y + 6); c.fill();
      c.fillStyle = "#fff"; c.fillRect(x + r / 2, y - 3, 2, 2);
    }
    c.fillStyle = "#000"; for (let y = 34; y < 56; y++) c.fillRect(52 + Math.round(2 * Math.sin(y / 3)), y, 3, 1);
  } },
];
const LIST = 255;                    // "opens": a list on the display instead of one game
const has = (mask, n) => !!(mask & (1 << n));
function games() {
  const d = link.device, on = d ? d.settings.games & d.info.games : 0;
  const state = (n) => {
    if (d && has(d.info.games, n)) return `<input class="check" id="game-${n}" data-game="${n}" type="checkbox" ${has(on, n) ? "checked" : ""}>`;
    return `<span class="small">${latest?.games?.includes(n) ? `Needs ${escape(latest.version)}` : n === 0 && !d ? "" : "Planned"}</span>`;
  };
  const enabled = GAMES.map((g, n) => n).filter((n) => has(on, n));
  $("games").innerHTML = `<section><h2>Games</h2>${d ? "" : "<p>Connect your Pixelini to choose its games.</p>"}
    ${GAMES.map((g, n) => `<div class="game"><canvas width="64" height="64" aria-hidden="true"></canvas><div><h3><label for="game-${n}">${g.name}</label></h3><p class="small">${g.text}</p></div>${state(n)}</div>`).join("")}</section>
    ${enabled.length ? `<section><div class="row"><label for="opens">Holding the button opens</label><select id="opens">${enabled.map((n) => `<option value="${n}" ${n === d.settings.opens ? "selected" : ""}>${GAMES[n].name}</option>`).join("")}${enabled.length > 1 ? `<option value="${LIST}" ${d.settings.opens === LIST ? "selected" : ""}>A list to choose from</option>` : ""}</select></div></section>` : ""}`;
  $("games").querySelectorAll("canvas").forEach((canvas, n) => {
    const work = document.createElement("canvas");
    work.width = work.height = 64;
    const context = work.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, 64, 64);
    GAMES[n].art(context);
    const { data } = context.getImageData(0, 0, 64, 64);
    paint(canvas, toMono(Float32Array.from({ length: 4096 }, (_, i) => data[4 * i] / 255), LOOK, 64), 64);
  });
}
$("games").onchange = ({ target }) => {
  const { settings, info } = link.device;
  if (target.id === "opens") return change({ opens: +target.value });
  const mask = (settings.games ^ (1 << target.dataset.game)) & info.games;
  let { opens } = settings;
  if (opens === LIST ? !(mask & (mask - 1)) : !has(mask, opens)) opens = Math.max(0, GAMES.findIndex((g, n) => has(mask, n)));
  change({ games: mask, opens });
};

// ---- Settings and firmware

const TIMES = [[30, "30 s"], [60, "1 min"], [120, "2 min"], [300, "5 min"], [600, "10 min"]];
const SHAKES = [[0, "Gentle"], [1, "Normal"], [2, "Firm"]];
function choice(id, label, options, value) {
  const list = options.some(([v]) => v === value) ? options : [...options, [value, `${value} s`]];
  return `<div class="row"><label for="set-${id}">${label}</label><select id="set-${id}">${list.map(([v, text]) => `<option value="${v}" ${v === value ? "selected" : ""}>${text}</option>`).join("")}</select></div>`;
}
const cell = (mv) => `${mv >= 2700 ? "good" : mv >= 2400 ? "low" : "nearly empty"}, ${(mv / 1000).toFixed(1)} V`;
function device() {
  const d = link.device;
  if (!d) {
    $("device").innerHTML = `<section><h2>Device</h2><p>Connect your Pixelini to change its settings or update its firmware.</p><div class="pick gap"><button type="button" class="main" id="connect-here">Connect</button></div></section>`;
    $("connect-here").onclick = connect;
    return;
  }
  const s = d.settings, newer = latest && latest.version !== d.info.version;
  $("device").innerHTML = `<section><h2>Device</h2><div class="row"><span>Battery</span><output>${cell(d.info.millivolts)}</output></div>
      <div class="row"><label for="set-name">Name</label><input id="set-name" type="text" maxlength="16" autocomplete="off" value="${escape(s.name)}"></div>
      ${choice("offAfter", "Switch off without motion", TIMES, s.offAfter)}${choice("shake", "Shake to wake", SHAKES, s.shake)}${choice("leaveGame", "Leave a game after", TIMES.slice(0, 4), s.leaveGame)}</section>
    <section><h2>Firmware</h2><div class="row"><span>Installed</span><output>${escape(d.info.version)}</output></div>
      <p>${!d.info.canUpdate ? "This Pixelini can't be updated over Bluetooth." : newer ? `Version ${escape(latest.version)} is ready. ${escape(latest.notes ?? "")}` : latest ? "This is the latest version." : "No newer version has been released."}</p>
      <ol id="steps" hidden><li>Send the update</li><li>Check it</li><li>Install and restart</li><li>Send the show again</li></ol>
      ${d.info.canUpdate ? `<div class="pick gap"><button type="button" class="main" id="update" ${newer ? "" : "disabled"}>Update firmware</button><button type="button" id="update-file">Use a file</button></div><input id="firmware" type="file" accept=".gbl" hidden>` : ""}</section>`;
  if (!d.info.canUpdate) return;
  $("update").onclick = async () => {
    try {
      const response = await fetch(`firmware/${encodeURIComponent(latest.file)}`);
      if (!response.ok) throw new DeviceError("The update could not be downloaded. Try again later.");
      await update(new Uint8Array(await response.arrayBuffer()));
    } catch (error) { report(error instanceof TypeError ? new DeviceError("The update could not be downloaded. Is the phone online?") : error); }
  };
  $("update-file").onclick = () => $("firmware").click();
  $("firmware").onchange = async ({ target }) => { const [file] = target.files; target.value = ""; if (file) await update(new Uint8Array(await file.arrayBuffer())); };
}
$("device").onchange = ({ target }) => {
  if (target.id === "set-name") return change({ name: target.value.trim() || "Pixelini" });
  if (target.id.startsWith("set-")) change({ [target.id.slice(4)]: +target.value });
};
async function findFirmware() {
  try {
    const response = await fetch("firmware/latest.json", { cache: "no-cache" });
    latest = response.ok ? await response.json() : null;
  } catch { latest = null; }
  if (!page.isBusy()) { games(); device(); }
}
async function update(data) {
  if (page.isBusy()) return;
  const again = page.canSend();
  const answer = await ask("Update firmware", `<p>Keep the phone next to your Pixelini until it has restarted.</p>
    <p>The update needs the space of the show on it. ${again ? "The show on this page is sent again afterwards." : "Send a show again afterwards."}</p>${buttons(["update", "Update firmware"], ["cancel", "Cancel"])}`);
  if (answer !== "update") return;
  status("");
  $("steps").hidden = false;
  $("steps").lastElementChild.hidden = !again;
  $("update-file").disabled = $("update").disabled = true;
  const steps = [...$("steps").children], WORDS = ["Sending", "Checking", "Installing", "Sending the show"];
  const step = (now, part) => {
    steps.forEach((li, i) => { li.className = i < now ? "done" : i === now ? "now" : ""; });
    $("update").textContent = part ? `${WORDS[now]} ${Math.round(part * 100)}%` : WORDS[now];
  };
  const before = link.device.info.version;
  try {
    await page.exclusively(async () => {
      await link.device.sendFirmware(data, step);
      if (again) await page.sendPlan((part) => step(3, part));
    });
    const now = link.device.info.version;
    status(now === before ? `Pixelini restarted with version ${now}.` : `Updated to version ${now}.`, true);
  } catch (error) { report(error); }
  if (link.device && !link.device.connected) link.device = null;
  linkChanged();
}

export function deviceViews(functions) {
  page = functions;
  games();
  device();
}
