# Interfaces

The contract between firmware, PC tool and games. Change it here first.

## Display update

`0x01, n x {line address 1..128, 16 pixel bytes, 0x00}, 0x00`: 2 + 18n bytes, always even.
Pixel x is bit `x % 8` (LSB = leftmost) of pixel byte `x / 8`. 1 = white. Address 1 is the top line.

This describes an upright display. Our own board has it upside down, so there every update must be
*rotated* by 180 degrees before it is sent:

- line address a becomes 129 - a,
- the 16 pixel bytes are reversed, and so are the 8 bits of each,
- the lines are put in the opposite order, so the addresses ascend again.

The size stays the same, and rotating twice gives the original. Games and all other firmware code draw
upright updates; `frame_draw()` rotates them if the board needs it. Clips are rotated by the PC tool.

## Clip file (`.wtv`), version 1

Little-endian. Written unchanged to flash. The place and the maximum size depend on the board:

| Board | Address | Maximum size |
|---|---|---|
| STK3402 (EFM32PG12) | `0x00010000` | `0xF0000` (983040) bytes |
| Own board (EFR32BG22) | `0x00040000` | `0x3A000` (237568) bytes |

| Offset | Type | Field |
|---|---|---|
| 0 | 4 bytes | magic `WTUB` |
| 4 | u16 | version = 1 |
| 6 | u16 | header size = 32 |
| 8 | u32 | total file size in bytes |
| 12 | u32 | CRC-32 (zlib) of bytes 32..end |
| 16 | u16 | width = 128 |
| 18 | u16 | height = 128 |
| 20 | u16 | frame count N, 1..65535 |
| 22 | u16 | frame period in 1/32768 s, 546..65535 (546 is 60 fps; the tool offers 1..30 fps) |
| 24 | u16 | loop start L, 0 <= L < N |
| 26 | u16 | flags: bit 0 = all display updates are rotated by 180 degrees; other bits 0 |
| 28 | u32 | table offset = 32 |

The table has N + 1 entries of 8 bytes: `u32 data offset from file start, u16 line count (0..128), u16 0`.
Entry 0 is the complete frame 0 (128 lines). Entry i (0 < i < N) turns the screen from frame i-1 into
frame i. Entry N turns the screen from frame N-1 into frame L. After entry N the player continues with
entry L + 1. For N = 1 the picture simply stays.

Line count 0 means nothing is sent; its offset is 0. Otherwise the offset is even and points to one
display update as above, with ascending line addresses.

Clip files on the PC are upright. The tool rotates a clip while sending it to a device that asks for that,
and sets the flag. A device plays both kinds: a clip that doesn't match its display is rotated in RAM,
update by update, which only costs battery life.

"Frame i" means what the device really shows, including any skipped small changes. Entry N must
reproduce the screen exactly as it was after entry L, so errors never build up over loops.

## Serial loading

115200 baud, 8N1, little-endian. The first byte only wakes the chip and may be lost. The PC sends one
request at a time and repeats it if no valid reply arrives in time; repeating is always safe.

- Request: `0xA5, u8 type, u16 length, u32 arg, payload[length], u32 CRC-32 of all before it`
- Reply: `0x5A, u8 type, u8 status, u8 protocol version = 1, u32 value, u32 CRC-32 of all before it`

| Type | arg | Payload | Reply value |
|---|---|---|---|
| `H` hello | clip size | none | bits 0..23: maximum clip size; bit 31: send clips rotated; other bits 0 |
| `D` data | offset, multiple of 2048 | 4..2048 bytes, multiple of 4 | offset |
| `E` end | 0 | none | 0 |

Status: 0 ok, 1 bad request, 2 flash error, 3 the clip in flash is not valid (reply to `E`).
The STK never sets bit 31, so it sees no difference. A tool that doesn't know the bit sends an upright clip,
which the device also plays.
Blocks are sent in ascending order. A device whose flash pages are larger than a block erases a page when
its first block arrives.
The PC repeats the hello every 0.15 s or faster. Without one within 0.4 s, or after 3 s of silence, the device goes back to what it was doing.
An interrupted transfer leaves no valid clip; the device then shows the test pattern until the next one.

## Bluetooth

**Proposed on 2026-12-28.** The web app speaks it (`device.js`), and `tool/tests/fake_pixelini.js` simulates the device's
side. No firmware has it yet.

The device can only be found while it is in loading mode: hold both buttons until the loading screen with the arrow
appears. That way nobody else can change it in passing. It leaves loading mode when a connection ends, or after a
minute without one. One service, UUID `7069786c-0000-4e69-8e69-706978656c69`, also in the advertisement; the
characteristics have 1 to 4 in place of the last 0 of `0000`. All numbers are little-endian.

| Characteristic | Access | Content |
|---|---|---|
| 1 info | read | 16 bytes, below |
| 2 settings | read, write | 28 bytes, below. Takes effect and is stored at once; the device corrects values it can't use |
| 3 request | write without response | the requests of "Serial loading" as a stream of bytes, cut anywhere |
| 4 reply | notify | the replies, likewise |

| Info: offset | Type | Field |
|---|---|---|
| 0 | u8 | version of this structure = 1; longer ones may follow with the same version |
| 1 | u8 | board: 2 = own board |
| 2 | u8, u8 | firmware version: major, minor |
| 4 | u32 | maximum clip size |
| 8 | u16 | battery in mV |
| 10 | u16 | longest write to the request characteristic (ATT MTU - 3) |
| 12 | u16 | games in the firmware, bit n = game n |
| 14 | u16 | bit 0: firmware updates work; other bits 0 |

| Settings: offset | Type | Field |
|---|---|---|
| 0 | u8 | version = 1 |
| 1 | u8 | shake to wake: 0 gentle, 1 normal, 2 firm |
| 2 | u16 | switch off after this many seconds without motion |
| 4 | u16 | leave a game after this many seconds without input |
| 6 | u16 | games that are switched on, bit n = game n |
| 8 | u8 | what holding button A opens: a game's number, or 255 for a list |
| 9 | 3 bytes | 0 |
| 12 | 16 bytes | name in UTF-8, padded with 0 |

Games: 0 falling blocks, 1 sand, 2 snow globe, 3 flock, 4 fish tank. A number is never used again for another game.

Clips are loaded exactly as over the serial port, with `H`, `D` and `E`. The page repeats a request after 3 s without a
reply, up to 4 times.

**Firmware updates** use the same blocks and the clip's flash as intermediate storage, so they cost no space of their
own, but the clip is lost and the page sends its show again afterwards:

| Type | arg | Reply value |
|---|---|---|
| `U` update | size of the GBL file | maximum size. The stored clip becomes invalid |
| `D` data | as for clips | |
| `I` install | 0 | 0 if the file is complete, for this board and correctly signed. The device then restarts and installs it |

After the restart the device can be connected to for a minute without a button. More status values: 4 battery too
low, 5 not firmware for this device.

The page looks for `firmware/latest.json` next to itself:
`{"version": "0.4", "file": "pixelini-0.4.gbl", "games": [0, 1], "notes": "It adds Sand."}`, with the file in the same folder.

## Battery model

`tool/src/pixelini/power_model.json`:
`{"sleep_ua": float, "update_uc": float, "line_uc": float, "measured": bool, "note": str}`

`average uA = sleep_ua + update_uc * (non-empty updates per second) + line_uc * (lines per second)`,
averaged over the loop (entries L+1..N). Costs are in microcoulombs at 3.3 V.

## Python package `tool/src/pixelini`

```python
# The web app in webui/static does its own conversion and encoding; tests compare it with this code.

# clipformat.py (no I/O, numpy only)
encode_clip(frames, fps, loop_start=0, skip_threshold=0) -> bytes  # frames: bool [N,128,128], True = white
parse_clip(data: bytes) -> Clip      # validates everything; raises ClipError
    # Clip: fps, frame_count, loop_start, line_counts (N+1 ints), size, rotated
rotate_clip(data: bytes) -> bytes    # rotates every display update and flips the flag
render_clip(data: bytes) -> ndarray  # bool [N+1,128,128], the upright screen after each table entry
clip_stats(data: bytes) -> dict      # size, max_size, frames, fps, duration_s, avg_lines, updates_per_s, lines_per_s

# convert.py
@dataclass class ConvertSettings:
    fps=10.0; start=0.0; duration=10.0      # seconds
    crop_zoom=1.0; crop_x=0.5; crop_y=0.5   # square crop, zoom >= 1, centre as a fraction of the picture
    brightness=0.0; contrast=1.0; gamma=1.0; sharpness=0.0; invert=False
    dither="bayer4"                         # bayer4 | bayer8 | floyd | threshold
    loop_start_s=0.0  # from the start of the trimmed clip
    skip_threshold=0      # changed pixels per line that may be ignored
probe(path) -> dict                         # duration, width, height, fps
load_gray(path, settings) -> ndarray        # uint8 [N,128,128], via ffmpeg
to_mono(gray, settings) -> ndarray          # bool [N,128,128]
convert(path, settings) -> bytes            # the finished clip

# power.py
load_model() -> dict
estimate(stats, model, capacity_mah) -> dict   # avg_ua, days

# source.py
fetch(url, dest_dir, progress=None) -> Path    # YouTube through yt-dlp

# device.py
flash_clip(path, serial=None) -> None          # Simplicity Commander, at 0x10000: only for the STK
send_clip(path, port=None, progress=None) -> None   # serial port; finds the STK by itself; rotates if asked
write_clip(path, progress=None) -> None        # serial port, or Commander if the board doesn't answer
```

## Games

Games are plain C without hardware access, so they also build and run on the PC.

```c
typedef enum { IN_LEFT = 1, IN_RIGHT = 2, IN_ROTATE = 4, IN_DROP = 8 } input_t; /* newly pressed */
void tetris_init(uint32_t seed);
/* Advances the game by dt_ms with the inputs pressed since the last call. Returns milliseconds until
 * it needs calling again without input (UINT32_MAX = only on input), so the chip can sleep. */
uint32_t tetris_step(uint32_t inputs, uint32_t dt_ms);
/* Writes a display update holding only the lines changed since the last call, or all lines if `full`.
 * `out` is 2-byte aligned with room for 2306 bytes. Returns the byte count, 0 if nothing changed. */
size_t tetris_render(uint8_t *out, bool full);
```
