// Sources of grey frames: pictures and videos read by the browser, or by the PC tool where it runs.
//
// A source is { kind, name, width, height, duration, read }. read(ticks, rate, area, onFrame) delivers a grey
// frame of `area` (in source pixels) for each of the times, given in 1/60 s in ascending order.
import { clamp } from "./convert.js";

export const TICKS_PER_S = 60;
const SHORT_SIDE = 192;      // of a frame; the display has 128 pixels
const MAX_LONG_SIDE = 1024;  // for panoramas

export class MediaError extends Error {}

function frameSize(area) {
  const scale = Math.min(1, SHORT_SIDE / Math.min(area.w, area.h), MAX_LONG_SIDE / Math.max(area.w, area.h));
  return { scale, w: Math.max(1, Math.round(area.w * scale)), h: Math.max(1, Math.round(area.h * scale)) };
}
const asFrame = (area, size, data) => ({ x: area.x, y: area.y, scale: size.scale, w: size.w, h: size.h, data });

const canvas = document.createElement("canvas");
const context = canvas.getContext("2d", { willReadFrequently: true });
function grab(image, area) {
  const size = frameSize(area);
  canvas.width = size.w;
  canvas.height = size.h;
  context.imageSmoothingQuality = "high";
  context.fillStyle = "#fff";  // behind transparent pictures
  context.fillRect(0, 0, size.w, size.h);
  context.drawImage(image, area.x, area.y, area.w, area.h, 0, 0, size.w, size.h);
  const { data } = context.getImageData(0, 0, size.w, size.h), grey = new Uint8Array(size.w * size.h);
  for (let i = 0; i < grey.length; i++) grey[i] = 0.299 * data[4 * i] + 0.587 * data[4 * i + 1] + 0.114 * data[4 * i + 2] + 0.5;
  return asFrame(area, size, grey);
}

function happens(target, name, ms) {
  return new Promise((resolve, reject) => {
    const end = (act) => () => {
      clearTimeout(timer);
      target.removeEventListener(name, good);
      target.removeEventListener("error", bad);
      act();
    };
    const good = end(resolve), bad = end(() => reject(new MediaError("unreadable"))), timer = setTimeout(bad, ms);
    target.addEventListener(name, good);
    target.addEventListener("error", bad);
  });
}

async function openPicture(file, name) {
  const image = new Image(), url = URL.createObjectURL(file), loaded = happens(image, "load", 20000);
  image.src = url;
  try { await loaded; } finally { URL.revokeObjectURL(url); }
  if (!image.naturalWidth) throw new MediaError("no size");
  return {
    kind: "picture", name, width: image.naturalWidth, height: image.naturalHeight, duration: 0,
    async read(ticks, rate, area, onFrame) { onFrame(ticks[0], grab(image, area)); },
  };
}

/** Calls to `work` run one after the other: a video can only be at one place at a time. */
function inTurn(work) {
  let last = Promise.resolve();
  return (...args) => {
    const mine = last.then(() => work(...args));
    last = mine.catch(() => {});
    return mine;
  };
}

async function openVideo(file, name) {
  const video = document.createElement("video"), url = URL.createObjectURL(file);
  video.muted = video.playsInline = true;
  video.preload = "auto";
  const loaded = happens(video, "loadeddata", 20000);
  video.src = url;
  video.load();
  try {
    await loaded;
    await video.play().then(() => video.pause(), () => {});  // iOS gives no pictures before the first play
    if (!video.videoWidth || !(video.duration > 0) || !Number.isFinite(video.duration)) throw new MediaError("no video");
  } catch (error) {
    URL.revokeObjectURL(url);
    throw error;
  }
  return {
    kind: "video", name, width: video.videoWidth, height: video.videoHeight, duration: video.duration,
    read: inTurn(async (ticks, rate, area, onFrame) => {
      for (const tick of ticks) {
        const seeked = happens(video, "seeked", 10000);
        video.currentTime = clamp(tick / TICKS_PER_S + 0.001, 0, Math.max(0, video.duration - 0.01));
        await seeked;
        onFrame(tick, grab(video, area));
      }
    }),
    close() { video.removeAttribute("src"); video.load(); URL.revokeObjectURL(url); },
  };
}

/** An animated GIF, or null if it has only one picture or the browser can't take it apart. */
async function openAnimation(file, name) {
  if (typeof ImageDecoder === "undefined" || !(await ImageDecoder.isTypeSupported(file.type))) return null;
  const decoder = new ImageDecoder({ data: await file.arrayBuffer(), type: file.type });
  await decoder.completed;
  await decoder.tracks.ready;
  const count = decoder.tracks.selectedTrack?.frameCount ?? 1;
  if (count < 2) { decoder.close(); return null; }
  const ends = [];
  let width, height, end = 0;
  for (let i = 0; i < count; i++) {
    const { image } = await decoder.decode({ frameIndex: i });
    end += (image.duration || 100000) / 1e6;
    ends.push(end);
    width = image.displayWidth;
    height = image.displayHeight;
    image.close();
  }
  return {
    kind: "video", name, width, height, duration: end,
    read: inTurn(async (ticks, rate, area, onFrame) => {
      for (const tick of ticks) {
        const at = ends.findIndex((e) => tick / TICKS_PER_S < e - 1e-6);
        const { image } = await decoder.decode({ frameIndex: at < 0 ? count - 1 : at });
        onFrame(tick, grab(image, area));
        image.close();
      }
    }),
    close() { decoder.close(); },
  };
}

export function toolSource(info, tool) {
  return {
    kind: "video", name: info.name, width: info.width, height: info.height, duration: info.duration,
    read: inTurn(async (ticks, rate, area, onFrame) => {
      const apart = rate < 1;       // far apart: one jump each is faster than reading everything between
      rate = apart ? 30 : Math.min(TICKS_PER_S, rate);
      const size = frameSize(area), bytes = size.w * size.h, gap = 3 * TICKS_PER_S / rate;
      for (let from = 0; from < ticks.length;) {
        let to = from + 1;
        while (!apart && to < ticks.length && ticks[to] - ticks[to - 1] <= gap && to - from < 100) to++;
        const index = (tick) => Math.round((tick - ticks[from]) / TICKS_PER_S * rate);
        const data = await tool.frames(info.id, {
          start: ticks[from] / TICKS_PER_S, rate, count: index(ticks[to - 1]) + 1,
          x: area.x, y: area.y, w: area.w, h: area.h, out_w: size.w, out_h: size.h,
        });
        const got = Math.floor(data.length / bytes);
        for (; from < to; from++) {
          const at = Math.min(got - 1, index(ticks[from]));
          if (at >= 0) onFrame(ticks[from], asFrame(area, size, data.subarray(at * bytes, (at + 1) * bytes)));
        }
      }
    }),
  };
}

/** Opens a file of the user. `tool` is the PC tool, or null. */
export async function openFile(file, tool, onProgress) {
  const name = file.name.replace(/\.[^.]+$/, "") || "Clip";
  if (file.type.startsWith("image/")) {
    if (/gif|webp|png/.test(file.type)) {
      const animation = await openAnimation(file, name).catch(() => null);
      if (animation) return animation;
    }
    if (!(tool && file.type === "image/gif")) return openPicture(file, name);
  }
  return tool ? toolSource(await tool.upload(file, onProgress), tool) : openVideo(file, name);
}

/** The eye that plays before the user has added anything. */
export function sampleEye() {
  const n = SHORT_SIDE;
  const shade = (x, y, t) => {
    const blink = Math.max(0, 1 - Math.abs((t % 3) - 2.6) * 6), open = 0.56 * (1 - blink) + 0.02;
    const lid = open * (1 - (x / 0.92) ** 2), px = 0.3 * Math.sin(t * Math.PI / 3), r = Math.hypot(x - px, y + 0.02);
    if (Math.abs(x) > 0.92 || Math.abs(y) > lid) {
      const edge = Math.abs(x) < 0.98 ? Math.abs(y) - Math.max(0, lid) : 1;
      if (edge < 0.05) return 0;
      if (y < 0 && edge < 0.24 && edge > 0.18 && Math.abs(x) < 0.8) return 0.1;
      return 0.8 - 0.25 * Math.hypot(x, y);
    }
    if (Math.hypot(x - px + 0.1, y + 0.14) < 0.07) return 1;
    if (r < 0.17) return 0;
    if (r < 0.4) return r > 0.37 ? 0 : 0.3 + 0.9 * (r - 0.17) + 0.12 * Math.sin(Math.atan2(y, x - px) * 22);
    return 1 - 0.35 * Math.max(0, Math.abs(x) - 0.45);
  };
  return {
    kind: "video", name: "Eye", width: n, height: n, duration: 6,
    async read(ticks, rate, area, onFrame) {
      for (const tick of ticks) {
        const data = new Uint8Array(n * n);
        for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
          data[y * n + x] = clamp(shade((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1, tick / TICKS_PER_S), 0, 1) * 255;
        }
        onFrame(tick, { x: 0, y: 0, scale: 1, w: n, h: n, data });
        await new Promise((done) => setTimeout(done));
      }
    },
  };
}
