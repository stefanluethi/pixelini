// Small helpers for the page: icons, the display's canvas, messages and dialogs.
import { SIZE } from "./convert.js";

export const $ = (id) => document.getElementById(id);
export const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const pause = (ms) => new Promise((done) => setTimeout(done, ms));

const ICONS = {
  play: ["#......", "###....", "#####..", "#######", "#####..", "###....", "#......"],
  pause: ["##...##", "##...##", "##...##", "##...##", "##...##", "##...##", "##...##"],
  left: ["...#...", "..##...", ".######", "#######", ".######", "..##...", "...#..."],
  right: ["...#...", "...##..", "######.", "#######", "######.", "...##..", "...#..."],
  remove: ["##...##", "###.###", ".#####.", "..###..", ".#####.", "###.###", "##...##"],
  plus: ["...#...", "...#...", "...#...", "#######", "...#...", "...#...", "...#..."],
  crop: [".#.....", "######.", ".#...#.", ".#...#.", ".#...#.", ".######", ".....#."],
  show: ["#########", "#.#.#.#.#", "#########", "#.......#", "#.......#", "#.......#", "#########", "#.#.#.#.#", "#########"],
  games: ["...###...", "...#.#...", "...#.#...", "####.####", "#.......#", "####.####", "...#.#...", "...#.#...", "...###..."],
  device: ["...###...", "..##.##..", ".#######.", ".#.....#.", ".#.....#.", ".#.....##", ".#.....#.", ".#.....#.", ".#######."],
};
export function icon(name, unit = 2) {
  const rows = ICONS[name], width = rows[0].length;
  const path = rows.map((row, y) => [...row].map((c, x) => (c === "#" ? `M${x} ${y}h1v1h-1z` : "")).join("")).join("");
  return `<svg aria-hidden="true" width="${width * unit}" height="${rows.length * unit}" viewBox="0 0 ${width} ${rows.length}"><path d="${path}"/></svg>`;
}

/** Draws a mono picture; lines for which shown(y) is false are black with a few dots. */
export function paint(canvas, bits, n = SIZE, shown = null) {
  const image = new ImageData(n, n), pixels = new Uint32Array(image.data.buffer), words = n / 32;
  for (let y = 0; y < n; y++) {
    const full = !shown || shown(y);
    for (let x = 0; x < n; x++) {
      const white = full ? (bits[y * words + (x >> 5)] >>> (x & 31)) & 1 : (x | y) % 4 === 0;
      pixels[y * n + x] = white ? 0xffffffff : 0xff000000;
    }
  }
  canvas.getContext("2d").putImageData(image, 0, 0);
}

/** A line at the top of the page. `stays` keeps it until the user closes it; `cancel` offers to stop the work. */
export function status(text, stays = false, cancel = null) {
  $("status").hidden = !text;
  $("status-text").textContent = text;
  $("status-close").hidden = !stays && !cancel;
  $("status-close").textContent = cancel ? "Cancel" : "OK";
  $("status-close").onclick = cancel ?? (() => status(""));
  if (stays) scrollTo({ top: 0 });
}

/** Shows a dialog and resolves with the data-do of the button used, or null if it was closed. */
export function ask(title, html) {
  const box = $("dialog");
  $("dialog-title").textContent = title;
  $("dialog-body").innerHTML = html;
  box.showModal();
  return new Promise((resolve) => {
    const act = (event) => { const button = event.target.closest("[data-do]"); if (button) box.close(button.dataset.do); };
    box.returnValue = "";
    box.addEventListener("click", act);
    box.addEventListener("close", () => { box.removeEventListener("click", act); resolve(box.returnValue || null); }, { once: true });
  });
}
export const buttons = (...list) => `<div class="pick">${list.map(([id, text], i) => `<button type="button" data-do="${id}" ${i ? "" : 'class="main"'}>${text}</button>`).join("")}</div>`;
