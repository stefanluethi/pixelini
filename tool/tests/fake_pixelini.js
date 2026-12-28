// A Pixelini made of software, for the tests: the Bluetooth interface of docs/interfaces.md.
import { crc32 } from "@@STATIC@@/clip.js";

export function fakeBluetooth(options = {}) {
  const fake = {
    clip: null, firmware: null, writes: 0, connections: 0, settingsWritten: 0,
    version: [0, 3], games: 1, capacity: 0x3a000, maxWrite: 244, rotated: true, millivolts: 2950, loseEvery: 0, status: {},
    memory: new Uint8Array(0x3a000).fill(0xff), size: 0, kind: "", buffer: [], ...options,
  };
  const settings = new Uint8Array(28);
  settings.set([1, 1, 0x2c, 0x01, 60, 0, 1, 0, 0, 0, 0, 0, ...new TextEncoder().encode("Pixelini")]);
  fake.settings = settings;
  const device = new EventTarget(), replies = new EventTarget();
  const drop = () => { if (device.gatt.connected) { device.gatt.connected = false; device.dispatchEvent(new Event("gattserverdisconnected")); } };
  fake.drop = drop;

  const reply = (type, status, value) => {
    const view = new DataView(new ArrayBuffer(12));
    view.setUint8(0, 0x5a); view.setUint8(1, type); view.setUint8(2, status); view.setUint8(3, 1); view.setUint32(4, value, true);
    view.setUint32(8, crc32(new Uint8Array(view.buffer, 0, 8)), true);
    replies.value = view;
    setTimeout(() => device.gatt.connected && replies.dispatchEvent(new Event("characteristicvaluechanged")));
  };
  const handle = (type, arg, payload) => {
    const letter = String.fromCharCode(type), status = fake.status[letter] ?? 0;
    if (status) return reply(type, status, 0);
    if (letter === "H" || letter === "U") {
      fake.kind = letter; fake.size = arg; fake.memory.fill(0xff);
      return reply(type, 0, letter === "H" ? (fake.capacity | (fake.rotated ? 1 << 31 : 0)) >>> 0 : fake.capacity);
    }
    if (letter === "D") {
      if (!fake.kind || arg % 2048 || payload.length % 4 || arg + payload.length > fake.capacity) return reply(type, 1, 0);
      fake.memory.set(payload, arg);
      return reply(type, 0, arg);
    }
    if (letter === "E") { fake.clip = fake.memory.slice(0, fake.size); return reply(type, 0, 0); }
    if (letter === "I") {
      fake.firmware = fake.memory.slice(0, fake.size);
      reply(type, 0, 0);
      return setTimeout(() => { fake.version = [0, 4]; fake.games = 3; fake.clip = null; drop(); }, 200);
    }
    reply(type, 1, 0);
  };
  const receive = (bytes) => {
    if (bytes.length > fake.maxWrite) throw new Error("longer than the connection allows");
    if (fake.loseEvery && ++fake.writes % fake.loseEvery === 0) return;    // lost on the way
    fake.buffer.push(...bytes);
    for (;;) {
      while (fake.buffer.length && fake.buffer[0] !== 0xa5) fake.buffer.shift();
      if (fake.buffer.length < 12) return;
      const length = fake.buffer[2] | (fake.buffer[3] << 8);
      if (length > 2048) { fake.buffer.shift(); continue; }
      if (fake.buffer.length < 12 + length) return;
      const packet = Uint8Array.from(fake.buffer.slice(0, 12 + length)), view = new DataView(packet.buffer);
      if (crc32(packet.subarray(0, 8 + length)) !== view.getUint32(8 + length, true)) { fake.buffer.shift(); continue; }
      fake.buffer.splice(0, 12 + length);
      handle(packet[1], view.getUint32(4, true), packet.subarray(8, 8 + length));
    }
  };
  const characteristics = {
    1: { readValue: async () => {
      const v = new DataView(new ArrayBuffer(16));
      v.setUint8(0, 1); v.setUint8(1, 2); v.setUint8(2, fake.version[0]); v.setUint8(3, fake.version[1]);
      v.setUint32(4, fake.capacity, true); v.setUint16(8, fake.millivolts, true); v.setUint16(10, fake.maxWrite, true);
      v.setUint16(12, fake.games, true); v.setUint16(14, 1, true);
      return v;
    } },
    2: {
      readValue: async () => new DataView(settings.slice().buffer),
      writeValueWithResponse: async (bytes) => { fake.settingsWritten++; settings.set(bytes); },
    },
    3: { writeValueWithoutResponse: async (bytes) => {
      if (!device.gatt.connected) throw new Error("not connected");
      receive(bytes);
    } },
    4: Object.assign(replies, { startNotifications: async () => {} }),
  };
  device.gatt = {
    connected: false,
    connect: async () => { fake.connections++; fake.buffer = []; device.gatt.connected = true; return device.gatt; },
    disconnect: drop,
    getPrimaryService: async () => ({ getCharacteristic: async (id) => characteristics[id[12]] }),
  };
  fake.bluetooth = { requestDevice: async () => { if (options.cancelled) throw Object.assign(new Error(), { name: "NotFoundError" }); return device; } };
  return fake;
}
