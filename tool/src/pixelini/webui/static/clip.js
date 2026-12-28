// The clip format of docs/interfaces.md. planClip() and writeClip() together do what encode_clip() in
// clipformat.py does, byte for byte. No access to the page.

const LINES = 128, WORDS = 4, HEADER = 32, ENTRY = 8, LINE_BYTES = 18, TICKS = 32768;
export const MAX_FRAMES = 65535;
export const WEARABLE_CAPACITY = 0x3a000;

const CRC_TABLE = Uint32Array.from({ length: 256 }, (_, i) => {
  for (let k = 0; k < 8; k++) i = i & 1 ? (i >>> 1) ^ 0xedb88320 : i >>> 1;
  return i;
});
export function crc32(bytes) {
  let crc = ~0;
  for (let i = 0; i < bytes.length; i++) crc = CRC_TABLE[(crc ^ bytes[i]) & 255] ^ (crc >>> 8);
  return ~crc >>> 0;
}

function popcount(v) {
  v -= (v >>> 1) & 0x55555555;
  v = (v & 0x33333333) + ((v >>> 2) & 0x33333333);
  return Math.imul((v + (v >>> 4)) & 0x0f0f0f0f, 0x01010101) >>> 24;
}
function wrongPixels(a, b, line) {
  let count = 0;
  for (let w = line * WORDS; w < (line + 1) * WORDS; w++) if (a[w] !== b[w]) count += popcount(a[w] ^ b[w]);
  return count;
}

/** Works out what is sent for each frame (mono pictures; a repeated picture should be the same object).
 * `screens` is what the display then really shows, `updates` has one more entry for the way back. */
export function planClip(frames, fps, loopStart = 0, skip = 0) {
  const period = Math.round(TICKS / fps), realFps = TICKS / period, refreshAfter = Math.max(1, Math.round(realFps));
  let screen = frames[0], wrong = false;
  const screens = [screen], updates = [{ lines: Array.from({ length: LINES }, (_, y) => y), screen }];
  const wrongFor = new Uint32Array(LINES);
  for (let i = 1; i < frames.length; i++) {
    const frame = frames[i], lines = [];
    if (frame !== frames[i - 1] || wrong) {
      const allowed = i === loopStart ? 0 : skip;
      wrong = false;
      for (let y = 0; y < LINES; y++) {
        const count = wrongPixels(frame, screen, y);
        if (count > allowed || (count > 0 && wrongFor[y] >= refreshAfter)) lines.push(y);
        else if (count > 0) { wrongFor[y]++; wrong = true; continue; }
        wrongFor[y] = 0;
      }
      if (lines.length) {
        const next = screen.slice();
        for (const y of lines) for (let w = y * WORDS; w < (y + 1) * WORDS; w++) next[w] = frame[w];
        screen = next;
      }
    }
    screens.push(screen);
    updates.push({ lines, screen });
  }
  const back = screens[loopStart], lines = [];
  for (let y = 0; y < LINES; y++) if (wrongPixels(back, screen, y)) lines.push(y);
  updates.push({ lines, screen: back });

  let size = HEADER + ENTRY * updates.length;
  for (const u of updates) if (u.lines.length) size += 2 + LINE_BYTES * u.lines.length;
  const loop = updates.slice(loopStart + 1), sent = loop.reduce((sum, u) => sum + u.lines.length, 0);
  return {
    period, loopStart, screens, updates, size,
    seconds: frames.length / realFps,
    linesPerFrame: sent / loop.length,
    linesPerSecond: sent / loop.length * realFps,
    updatesPerSecond: loop.filter((u) => u.lines.length).length / loop.length * realFps,
  };
}

const REVERSED = Uint8Array.from({ length: 256 }, (_, v) => {
  let r = 0;
  for (let bit = 0; bit < 8; bit++) if (v & (1 << bit)) r |= 128 >> bit;
  return r;
});

/** The clip file. `rotated` is for a display that is mounted upside down. */
export function writeClip(plan, rotated = false) {
  const data = new Uint8Array(plan.size), view = new DataView(data.buffer), count = plan.updates.length;
  let offset = HEADER + ENTRY * count;
  plan.updates.forEach(({ lines, screen }, i) => {
    if (!lines.length) return;
    view.setUint32(HEADER + ENTRY * i, offset, true);
    view.setUint16(HEADER + ENTRY * i + 4, lines.length, true);
    data[offset++] = 1;
    const bytes = new Uint8Array(screen.buffer, screen.byteOffset, screen.byteLength);
    for (const y of rotated ? lines.slice().reverse() : lines) {
      data[offset] = rotated ? LINES - y : y + 1;
      for (let b = 0; b < 16; b++) data[offset + 1 + b] = rotated ? REVERSED[bytes[y * 16 + 15 - b]] : bytes[y * 16 + b];
      offset += LINE_BYTES;
    }
    offset++;
  });
  data.set([0x57, 0x54, 0x55, 0x42]);
  view.setUint16(4, 1, true);
  view.setUint16(6, HEADER, true);
  view.setUint32(8, plan.size, true);
  view.setUint32(12, crc32(data.subarray(HEADER)), true);
  view.setUint16(16, LINES, true);
  view.setUint16(18, LINES, true);
  view.setUint16(20, count - 1, true);
  view.setUint16(22, plan.period, true);
  view.setUint16(24, plan.loopStart, true);
  view.setUint16(26, rotated ? 1 : 0, true);
  view.setUint32(28, HEADER, true);
  return data;
}

/** Days on a battery, with the model of power_model.json. */
export function batteryDays(plan, model, capacityMah) {
  const average = model.sleep_ua + model.update_uc * plan.updatesPerSecond + model.line_uc * plan.linesPerSecond;
  return capacityMah * 1000 / average / 24;
}
