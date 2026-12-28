// Pixelini over Web Bluetooth, see "Bluetooth" in docs/interfaces.md. No access to the page.
import { crc32 } from "./clip.js";

const uuid = (n) => `7069786c-000${n}-4e69-8e69-706978656c69`;
export const SERVICE = uuid(0);
const INFO = uuid(1), SETTINGS = uuid(2), REQUEST = uuid(3), REPLY = uuid(4);
const BLOCK = 2048, SEND_ROTATED = 0x80000000, REPLY_SIZE = 12;
const REPLY_WAIT = 3000, INSTALL_WAIT = 90000;
const STATUS = {
  1: "Pixelini refused the data. Its firmware may be too old for this page.",
  2: "Pixelini could not write its memory.",
  3: "The data arrived damaged. Send it again.",
  4: "The battery is too low for this. Put in a new cell first.",
  5: "This is not firmware for this Pixelini.",
};

export class DeviceError extends Error {}
const pause = (ms) => new Promise((done) => setTimeout(done, ms));

export function readInfo(view) {
  if (view.byteLength < 16 || view.getUint8(0) !== 1) throw new DeviceError("This Pixelini needs a newer version of this page.");
  return {
    board: view.getUint8(1),
    version: `${view.getUint8(2)}.${view.getUint8(3)}`,
    capacity: view.getUint32(4, true),
    millivolts: view.getUint16(8, true),
    maxWrite: view.getUint16(10, true),
    games: view.getUint16(12, true),       // bit n: game n is in the firmware
    canUpdate: !!(view.getUint16(14, true) & 1),
  };
}
export function readSettings(view) {
  if (view.byteLength < 28 || view.getUint8(0) !== 1) throw new DeviceError("This Pixelini needs a newer version of this page.");
  const name = new Uint8Array(view.buffer, view.byteOffset + 12, 16), end = name.indexOf(0);
  return {
    shake: view.getUint8(1), offAfter: view.getUint16(2, true), leaveGame: view.getUint16(4, true),
    games: view.getUint16(6, true), opens: view.getUint8(8),
    name: new TextDecoder().decode(end < 0 ? name : name.subarray(0, end)),
  };
}
export function writeSettings(settings) {
  const bytes = new Uint8Array(28), view = new DataView(bytes.buffer);
  view.setUint8(0, 1);
  view.setUint8(1, settings.shake);
  view.setUint16(2, settings.offAfter, true);
  view.setUint16(4, settings.leaveGame, true);
  view.setUint16(6, settings.games, true);
  view.setUint8(8, settings.opens);
  let length = 0;
  for (const char of settings.name) {      // whole characters only
    const part = new TextEncoder().encode(char);
    if (length + part.length > 16) break;
    bytes.set(part, 12 + length);
    length += part.length;
  }
  return bytes;
}

export const supported = () => !!navigator.bluetooth;

export class Pixelini {
  /** Lets the user choose a device; returns null if they close the browser's list. */
  static async choose(onLost) {
    let device;
    try {
      device = await navigator.bluetooth.requestDevice({ filters: [{ services: [SERVICE] }] });
    } catch (error) {
      if (error.name === "NotFoundError") return null;
      throw new DeviceError(error.name === "SecurityError" || error.name === "NotAllowedError"
        ? "The browser is not allowed to use Bluetooth. Allow it in the phone's settings."
        : "Bluetooth is not available. Is it switched on?");
    }
    const pixelini = new Pixelini(device, onLost);
    await pixelini.open();
    return pixelini;
  }

  constructor(device, onLost) {
    this.device = device;
    this.expected = false;     // a disconnection we asked for
    this.received = [];
    this.wake = () => {};
    device.addEventListener("gattserverdisconnected", () => {
      this.wake();
      if (!this.expected) onLost();
    });
  }

  get connected() { return this.device.gatt.connected; }

  async open() {
    try {
      const server = await this.device.gatt.connect(), service = await server.getPrimaryService(SERVICE);
      [this.info$, this.settings$, this.request$, this.reply$] =
        await [INFO, SETTINGS, REQUEST, REPLY].reduce(async (list, id) => [...await list, await service.getCharacteristic(id)], []);
      this.info = readInfo(await this.info$.readValue());
      this.settings = readSettings(await this.settings$.readValue());
      this.reply$.addEventListener("characteristicvaluechanged", (event) => {
        const { value } = event.target;
        this.received.push(...new Uint8Array(value.buffer, value.byteOffset, value.byteLength));
        this.wake();
      });
      await this.reply$.startNotifications();
    } catch (error) {
      this.close();
      throw error instanceof DeviceError ? error : new DeviceError("The connection failed. Hold Pixelini close and try again.");
    }
  }

  close() {
    this.expected = true;
    this.device.gatt.disconnect();
  }

  async saveSettings(changes) {
    const next = { ...this.settings, ...changes };
    try {
      await this.settings$.writeValueWithResponse(writeSettings(next));
      this.settings = readSettings(await this.settings$.readValue());
    } catch {
      throw new DeviceError("The setting was not saved. Is Pixelini still close?");
    }
  }

  /** Sends one request, repeating it until its reply arrives. Returns the reply's value. */
  async request(type, arg, payload = new Uint8Array(0), wait = REPLY_WAIT) {
    const packet = new Uint8Array(12 + payload.length), view = new DataView(packet.buffer);
    packet[0] = 0xa5;
    packet[1] = type.charCodeAt(0);
    view.setUint16(2, payload.length, true);
    view.setUint32(4, arg, true);
    packet.set(payload, 8);
    view.setUint32(8 + payload.length, crc32(packet.subarray(0, 8 + payload.length)), true);
    const step = Math.min(512, Math.max(20, this.info.maxWrite));
    for (let attempt = 0; attempt < 4 && this.connected; attempt++) {
      this.received = [];
      try {
        for (let at = 0; at < packet.length; at += step) {
          await this.request$.writeValueWithoutResponse(packet.subarray(at, at + step));
        }
      } catch {
        await pause(100);
        continue;
      }
      const reply = await this.reply(packet[1], type === "D" ? arg : null, wait);
      if (reply === null) continue;
      if (reply.status) throw new DeviceError(STATUS[reply.status] ?? `Pixelini reported error ${reply.status}.`);
      return reply.value;
    }
    throw new DeviceError("The connection to Pixelini was lost. Hold it close and try again.");
  }

  async reply(type, value, wait) {
    const end = Date.now() + wait;
    while (Date.now() < end && this.connected) {
      while (this.received.length >= REPLY_SIZE) {
        const bytes = Uint8Array.from(this.received.slice(0, REPLY_SIZE)), view = new DataView(bytes.buffer);
        if (bytes[0] !== 0x5a || crc32(bytes.subarray(0, 8)) !== view.getUint32(8, true)) { this.received.shift(); continue; }
        this.received.splice(0, REPLY_SIZE);
        if (bytes[1] !== type || (value !== null && !bytes[2] && view.getUint32(4, true) !== value)) continue;  // a late one
        if (bytes[3] !== 1) throw new DeviceError("This Pixelini needs a newer version of this page.");
        return { status: bytes[2], value: view.getUint32(4, true) };
      }
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, Math.max(1, end - Date.now()));
        this.wake = () => { clearTimeout(timer); resolve(); };
      });
    }
    return null;
  }

  async blocks(data, onProgress) {
    const padded = new Uint8Array(Math.ceil(data.length / 4) * 4).fill(0xff);
    padded.set(data);
    for (let at = 0; at < padded.length; at += BLOCK) {
      await this.request("D", at, padded.subarray(at, at + BLOCK));
      onProgress(Math.min(1, (at + BLOCK) / padded.length));
    }
  }

  /** `write(rotated)` gives the clip file, turned by 180 degrees if the display needs it. */
  async sendClip(size, write, onProgress) {
    const hello = await this.request("H", size), capacity = hello & 0xffffff;
    if (size > capacity) throw new DeviceError(`The show has ${Math.ceil(size / 1024)} KB, but this Pixelini holds only ${Math.floor(capacity / 1024)} KB.`);
    await this.blocks(write(!!(hello & SEND_ROTATED)), onProgress);
    await this.request("E", 0);
  }

  /** Sends firmware, lets Pixelini check and install it, and connects again after its restart. */
  async sendFirmware(data, onStep) {
    onStep(0, 0);
    const capacity = await this.request("U", data.length);
    if (data.length > capacity) throw new DeviceError("This firmware file is too big for this Pixelini.");
    await this.blocks(data, (part) => onStep(0, part));
    onStep(1, 0);
    this.expected = true;
    try {
      try {
        await this.request("I", 0, undefined, 20000);  // checks the signature; restarts after the reply
      } catch (error) {
        if (this.connected) throw error;               // otherwise it restarted before the reply came through
      }
      onStep(2, 0);
      const end = Date.now() + INSTALL_WAIT;
      for (let wait = 0; this.connected && wait < 50; wait++) await pause(100);
      this.device.gatt.disconnect();
      for (;;) {
        await pause(1500);
        try { return await this.open(); } catch (error) {
          if (Date.now() > end) throw new DeviceError("The update was sent, but Pixelini did not come back. Hold both buttons until the arrow appears, then connect again.");
        }
      }
    } finally {
      this.expected = false;
    }
  }
}
