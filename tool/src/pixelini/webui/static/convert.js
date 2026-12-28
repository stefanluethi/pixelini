// Grey pictures to black and white, the same steps as convert.py. No access to the page.
//
// A grey frame is { x, y, scale, w, h, data }: w x h bytes that show the source from its pixel (x, y) on,
// with `scale` frame pixels per source pixel. A mono picture is a Uint32Array with 1 bit per pixel,
// 1 = white, the lowest bit on the left: 4 words per line for the display's 128 pixels.

export const SIZE = 128;
export const LOOK = {
  brightness: 0, contrast: 1, gamma: 1, sharpness: 0, dither: "bayer4", invert: false, zoom: 1, cx: 0.5, cy: 0.5,
};
export const clamp = (v, low, high) => Math.min(high, Math.max(low, v));

/** The square of the source that is shown, in source pixels. */
export function cropSquare(width, height, look) {
  const side = Math.min(width, height) / look.zoom;
  return {
    x: clamp(width * look.cx - side / 2, 0, width - side),
    y: clamp(height * look.cy - side / 2, 0, height - side),
    side,
  };
}

/** For n outputs from `start` on, each `step` wide: the inputs they cover, and how much of each. */
function overlaps(start, step, n, size) {
  return Array.from({ length: n }, (_, i) => {
    const a = clamp(start + i * step, 0, size - 1e-3), b = clamp(start + (i + 1) * step, a + 1e-3, size);
    const first = Math.floor(a), weights = [];
    for (let k = first; k < b; k++) weights.push((Math.min(b, k + 1) - Math.max(a, k)) / (b - a));
    return { first, weights };
  });
}

/** The square, scaled to n x n grey levels 0..1 by averaging. */
export function scaleSquare(frame, square, n = SIZE) {
  const step = square.side * frame.scale / n;
  const columns = overlaps((square.x - frame.x) * frame.scale, step, n, frame.w);
  const rows = overlaps((square.y - frame.y) * frame.scale, step, n, frame.h);
  const out = new Float32Array(n * n), cache = new Map();
  const narrow = (y) => {
    if (!cache.has(y)) {
      const line = new Float32Array(n), at = y * frame.w;
      for (let x = 0; x < n; x++) {
        const { first, weights } = columns[x];
        let sum = 0;
        for (let k = 0; k < weights.length; k++) sum += weights[k] * frame.data[at + first + k];
        line[x] = sum / 255;
      }
      cache.set(y, line);
    }
    return cache.get(y);
  };
  for (let y = 0; y < n; y++) {
    const { first, weights } = rows[y];
    for (let k = 0; k < weights.length; k++) {
      const line = narrow(first + k), weight = weights[k];
      for (let x = 0; x < n; x++) out[y * n + x] += weight * line[x];
    }
  }
  return out;
}

function bayer(size) {
  let m = [[0]];
  while (m.length < size) {
    const n = m.length;
    m = Array.from({ length: 2 * n }, (_, y) => Array.from({ length: 2 * n }, (_, x) =>
      4 * m[y % n][x % n] + (y < n ? (x < n ? 0 : 2) : (x < n ? 3 : 1))));
  }
  return m.map((row) => row.map((v) => (v + 0.5) / size ** 2));
}
const PATTERNS = { bayer4: bayer(4), bayer8: bayer(8) };

function sharpen(level, amount, n) {
  const rows = new Float32Array(n * n), blurred = new Float32Array(n * n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const up = Math.max(0, y - 1) * n, down = Math.min(n - 1, y + 1) * n;
    rows[y * n + x] = (level[up + x] + 2 * level[y * n + x] + level[down + x]) / 4;
  }
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const at = y * n;
    blurred[at + x] = (rows[at + Math.max(0, x - 1)] + 2 * rows[at + x] + rows[at + Math.min(n - 1, x + 1)]) / 4;
  }
  for (let i = 0; i < level.length; i++) level[i] += amount * (level[i] - blurred[i]);
}

/** Adjusts and dithers n x n grey levels (n a multiple of 32). Changes `level`. */
export function toMono(level, look, n = SIZE) {
  if (look.sharpness) sharpen(level, look.sharpness, n);
  for (let i = 0; i < level.length; i++) {
    let v = clamp((level[i] - 0.5) * look.contrast + 0.5 + look.brightness, 0, 1);
    if (look.gamma !== 1) v **= 1 / look.gamma;
    level[i] = look.invert ? 1 - v : v;
  }
  const words = n / 32, bits = new Uint32Array(n * words);
  const pattern = PATTERNS[look.dither], diffuse = look.dither === "floyd";
  for (let y = 0; y < n; y++) {
    const thresholds = pattern?.[y % pattern.length];
    for (let x = 0; x < n; x++) {
      const i = y * n + x, v = level[i];
      const white = thresholds ? v > thresholds[x % thresholds.length] : v >= 0.5;
      if (white) bits[y * words + (x >> 5)] |= 1 << (x & 31);
      if (diffuse) {
        const error = (v - white) / 16;
        if (x + 1 < n) level[i + 1] += error * 7;
        if (y + 1 < n) {
          if (x > 0) level[i + n - 1] += error * 3;
          level[i + n] += error * 5;
          if (x + 1 < n) level[i + n + 1] += error;
        }
      }
    }
  }
  return bits;
}
