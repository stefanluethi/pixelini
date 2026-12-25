/* Runs the complete firmware except the chip drivers in simulated time: the display, the motion sensor,
 * the buttons, the flash and a PC on the serial port are simulated. Built once for each board. */
#include "board.h"
#include "check.h"
#include "clip.h"
#include "crc.h"
#include "flash.h"
#include "games/input.h"
#include "games/tetris.h"
#include "i2c.h"
#include "input.h"
#include "memlcd.h"
#include "motion.h"
#include "power.h"
#include "serial.h"
#include "ticks.h"
#include <math.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

int app_main(void);

#define S(seconds) ((uint64_t)((seconds) * 32768.0))
#define STEP 16u /* ticks */

static uint64_t now; /* since the start */
static uint32_t clock_offset;
static bool initialised, fast;

/* ---- Scenario ---- */

static void (*motion)(double mg[3]); /* what happens to the device at `now` */
static void (*script)(void); /* called at every time step */
static void (*finish)(void);
static uint64_t end;

/* ---- Display, as the viewer sees it ---- */

static bool panel[LCD_H][LCD_W];
static bool panel_on;
static unsigned updates;

static bool seen(int x, int y)
{
  return BOARD_UPSIDE_DOWN ? panel[LCD_H - 1 - y][LCD_W - 1 - x] : panel[y][x];
}

void memlcd_init(void)
{
  panel_on = true;
}

void memlcd_power(bool on)
{
  CHECK(BOARD_WEARABLE && on != panel_on);
  panel_on = on;
  for (int i = 0; i < LCD_H * LCD_W; i++) {
    panel[i / LCD_W][i % LCD_W] = true;
  }
}

void memlcd_set_clock(uint32_t hz)
{
  CHECK(hz == HFCLK_HZ || hz == HFCLK_FAST_HZ);
}

void memlcd_send(const void *data, size_t bytes)
{
  const uint8_t *p = data;
  CHECK(panel_on && (uintptr_t)data % 2 == 0);
  CHECK(bytes >= 20 && bytes <= 2306 && (bytes - 2) % 18 == 0 && p[0] == 1 && p[bytes - 1] == 0);
  int last = 0;
  for (size_t at = 1; at < bytes - 1; at += 18) {
    CHECK(p[at] > last && p[at] <= 128 && p[at + 17] == 0);
    last = p[at];
    for (int x = 0; x < LCD_W; x++) {
      panel[last - 1][x] = (p[at + 1 + (size_t)x / 8] >> (x % 8)) & 1;
    }
  }
  updates++;
}

/* ---- Buttons ---- */

static uint32_t down, presses;
static bool long_press;
static uint64_t hold_from;

static void button(uint32_t which, bool pressed)
{
  if (pressed && !(down & which)) {
    down |= which;
    presses |= which;
    ticks_wake = true;
    if (which == BUTTON_0) {
      hold_from = now;
    }
  } else if (!pressed) {
    down &= ~which;
  }
}

void input_init(void) {}
uint32_t input_down(void) { return down; }

uint32_t input_take_presses(void)
{
  uint32_t p = presses;
  presses = 0;
  return p;
}

bool input_take_long_press(void)
{
  bool l = long_press;
  long_press = false;
  return l;
}

/* ---- Moving: slider or tilt ---- */

#if BOARD_WEARABLE
void move_start(void) { motion_tilt_start(); }
void move_stop(void) {}
int move_read(void) { return motion_tilt(); }
#else
static int slider;
void move_start(void) {}
void move_stop(void) {}
int move_read(void) { return slider; }
#endif

#if BOARD_WEARABLE

/* ---- Motion sensor, a model of the data sheet's description ---- */

static struct {
  bool missing, stuck; /* stuck: reports motion all the time */
  uint8_t reg[0x40];
  uint64_t next_sample, valid_at;
  bool act, release;
  double low[3]; /* what the high-pass filter takes away */
  unsigned measurements;
} sensor;

/* Its supply. If it hangs, only a proper restart helps. */
static struct {
  bool on, hung;
  uint64_t off_at, ready_at;
  unsigned starts;
} supply;

static bool answers(void)
{
  CHECK(supply.on);
  return !sensor.missing && !supply.hung && now >= supply.ready_at;
}

static bool int1(void)
{
  return sensor.act && (sensor.reg[0x23] & 0x20);
}

static bool pin_wakes;

static void sensor_step(void)
{
  if (!supply.on || supply.hung || !sensor.reg[0x20] || now < sensor.next_sample) {
    return;
  }
  sensor.next_sample = now + (sensor.reg[0x20] == 0x10 ? S(0.625) : S(0.02));
  if (sensor.release) {
    sensor.act = sensor.release = false;
  }
  double mg[3], threshold = (sensor.reg[0x34] & 0x3F) * 31.25;
  motion(mg);
  for (int i = 0; i < 3; i++) {
    double limited = fmax(-2000, fmin(2000, mg[i]));
    if ((sensor.reg[0x3F] & 0x20) && (fabs(limited - sensor.low[i]) > threshold || (sensor.stuck && threshold < 1900))) {
      sensor.act = true;
    }
    sensor.low[i] += (limited - sensor.low[i]) * 0.95; /* settles to 95 % within one sample */
  }
}

static void advance(uint32_t ticks);

static void sensor_reset(void)
{
  bool missing = sensor.missing, stuck = sensor.stuck;
  unsigned measurements = sensor.measurements;
  memset(&sensor, 0, sizeof sensor);
  sensor.reg[0x21] = 0x04;
  sensor.missing = missing;
  sensor.stuck = stuck;
  sensor.measurements = measurements;
}

void i2c_power(bool on)
{
  CHECK(initialised && !fast && !pin_wakes);
  if (!on) {
    supply.on = false;
    supply.off_at = now;
    sensor_reset();
    return;
  }
  CHECK(!supply.on && now - supply.off_at >= S(0.0105)); /* 0.5 ms for the capacitors */
  advance(S(0.001));
  supply.on = true;
  supply.hung = false;
  supply.ready_at = now + S(0.02);
  supply.starts++;
}

bool i2c_write(uint8_t address, uint8_t reg, uint8_t value)
{
  CHECK(address == 0x19);
  if (!answers()) {
    return false;
  }
  if (reg == 0x21 && value == 0x40) {
    sensor_reset();
    return true;
  }
  CHECK((reg >= 0x20 && reg <= 0x25) || (reg >= 0x34 && reg <= 0x36) || reg == 0x3F);
  /* While it measures, only the threshold may be changed. */
  CHECK(!sensor.reg[0x20] || reg == 0x34 || (reg == 0x20 && value == 0));
  CHECK(reg != 0x21 || value == 0x0C);
  if (reg == 0x20) {
    CHECK(value == 0 || value == 0x10 || value == 0x40); /* off, 1.6 Hz, 50 Hz, all in low-power mode 1 */
    sensor.next_sample = now + S(value == 0x10 ? 0.625 : 0.02);
    sensor.valid_at = now + S(0.02);
    sensor.measurements += value == 0x40;
  }
  sensor.reg[reg] = value;
  return true;
}

bool i2c_read(uint8_t address, uint8_t reg, uint8_t *data, uint8_t len)
{
  CHECK(address == 0x19);
  if (!answers()) {
    return false;
  }
  if (reg == 0x0F && len == 1) {
    *data = 0x44;
  } else if (reg == 0x38 && len == 1) {
    /* The latch only works with the event routed to a pin. */
    CHECK(sensor.reg[0x20] == 0x10 && (sensor.reg[0x22] & 0x10) && (sensor.reg[0x23] & 0x20));
    *data = sensor.act ? 0x0C : 0x00;
    sensor.release = sensor.act;
  } else {
    CHECK(reg == 0x28 && len == 6 && sensor.reg[0x20] == 0x40 && now >= sensor.valid_at);
    CHECK(sensor.reg[0x25] == 0x10 && sensor.reg[0x21] == 0x0C); /* 4 g; whole samples, next address by itself */
    double mg[3];
    motion(mg);
    for (int i = 0; i < 3; i++) {
      int steps = (int)lround(mg[i] / 1.952);
      steps = steps > 2047 ? 2047 : steps < -2048 ? -2048 : steps;
      unsigned raw = (unsigned)steps << 4;
      data[2 * i] = (uint8_t)raw;
      data[2 * i + 1] = (uint8_t)(raw >> 8);
    }
  }
  return true;
}

bool motion_pin_high(void) { return int1(); }

void motion_pin_wake(bool on)
{
  pin_wakes = on;
  if (on && int1()) {
    ticks_wake = true;
  }
}
#endif

/* ---- Time ---- */

volatile bool ticks_wake;
static bool stays_awake;

void power_init(void) {}
void power_stay_awake(bool on) { stays_awake = on; }

void power_fast(bool on)
{
  CHECK(on != fast);
  fast = on;
}

uint32_t ticks_now(void)
{
  return (uint32_t)now + clock_offset;
}

static void advance(uint32_t ticks)
{
  now += ticks;
  script();
  if (now >= end) {
    finish();
    exit(0);
  }
  if ((down & BUTTON_0) && hold_from && now - hold_from >= S(1.5)) {
    hold_from = 0;
    long_press = ticks_wake = true;
  }
#if BOARD_WEARABLE
  bool before = int1();
  sensor_step();
  if (!before && int1() && pin_wakes) {
    ticks_wake = true;
  }
#endif
}

void ticks_init(void) { initialised = true; }

bool ticks_sleep_until(uint32_t when)
{
  CHECK(initialised && !fast);
  CHECK((int32_t)(when - ticks_now()) <= 0x40000000);
  uint32_t limit = BOARD_WEARABLE ? S(8) : UINT32_MAX;
  for (uint32_t slept = 0; !ticks_wake; slept += STEP) {
    int32_t left = (int32_t)(when - ticks_now());
    if (left <= 0) {
      return true;
    }
    if (slept >= limit) {
      return false;
    }
    advance(left < (int32_t)STEP ? (uint32_t)left : STEP);
  }
  ticks_wake = false;
  return false;
}

/* ---- PC on the serial port ---- */

static uint8_t rx[4096];
static uint32_t rx_len, rx_at;
static bool requested, serial_armed = true;

static struct {
  const uint8_t *clip;
  uint32_t size, sent, stop_at;
  bool active, finished;
  uint32_t hello;
  uint8_t end_status;
} pc;

static void line_send(const void *data, uint32_t n)
{
  CHECK(n <= sizeof rx);
  memcpy(rx, data, n);
  rx_len = n;
  rx_at = 0;
  if (serial_armed) {
    serial_armed = false;
    requested = true;
    ticks_wake = true;
  }
}

static void request(uint8_t type, uint32_t arg, const void *payload, uint32_t len)
{
  uint8_t packet[8 + 2048 + 4] = { 0xA5, type, (uint8_t)len, (uint8_t)(len >> 8) };
  memcpy(packet + 4, &arg, 4);
  if (len) {
    memcpy(packet + 8, payload, len);
  }
  uint32_t crc = crc32(packet, 8 + len);
  memcpy(packet + 8 + len, &crc, 4);
  line_send(packet, 12 + len);
}

/* Starts sending a clip, up to `stop_at` bytes. */
static void pc_load(const uint8_t *clip, uint32_t size, uint32_t stop_at)
{
  pc.clip = clip;
  pc.size = size;
  pc.stop_at = stop_at;
  pc.sent = 0;
  pc.active = true;
  pc.finished = false;
  request('H', size, NULL, 0);
}

static void pc_answer(const uint8_t *r)
{
  uint32_t value, crc;
  memcpy(&value, r + 4, 4);
  memcpy(&crc, r + 8, 4);
  CHECK(r[0] == 0x5A && r[3] == 1 && crc == crc32(r, 8));
  if (!pc.active) {
    return;
  }
  if (r[1] == 'H') {
    pc.hello = value;
  } else if (r[1] == 'D') {
    CHECK(r[2] == 0 && value == pc.sent);
    pc.sent += 2048;
  } else {
    pc.end_status = r[2];
    pc.active = false;
    pc.finished = true;
    return;
  }
  if (pc.sent >= pc.stop_at) {
    pc.active = false; /* unplugged */
  } else if (pc.sent >= pc.size) {
    request('E', 0, NULL, 0);
  } else {
    uint32_t n = pc.size - pc.sent < 2048 ? pc.size - pc.sent : 2048;
    request('D', pc.sent, pc.clip + pc.sent, n);
  }
}

void serial_init(void) {}
void serial_start(void) { CHECK(fast); }
void serial_stop(void) {}
bool serial_requested(void) { return requested; }

void serial_rearm(void)
{
  requested = false;
  serial_armed = true;
}

bool serial_receive(uint8_t *p, uint32_t n, uint32_t timeout)
{
  for (uint32_t waited = 0; n;) {
    if (rx_at < rx_len) {
      *p++ = rx[rx_at++];
      n--;
      waited = 0;
      now += 3; /* 115200 baud */
    } else if (waited > timeout) {
      return false;
    } else {
      advance(STEP);
      waited += STEP;
    }
  }
  return true;
}

void serial_send(const uint8_t *p, uint32_t n)
{
  CHECK(n == 12);
  pc_answer(p);
}

/* ---- Game, observed ---- */

static uint32_t game_inputs, game_steps;
static uint64_t last_game_step;

uint32_t spy_step(uint32_t inputs, uint32_t dt_ms)
{
  game_inputs |= inputs;
  game_steps++;
  last_game_step = now;
  return tetris_step(inputs, dt_ms);
}

static bool in_game(void)
{
  return last_game_step && now - last_game_step < S(1.5);
}

/* ---- Clips for testing ---- */

#define FRAMES 3

static bool picture(int i, int x, int y)
{
  return ((x * 7 + y * 13 + i * 31) ^ (x * y / 5)) & 4 ? true : false;
}

/* All lines of every frame change. The period is half a second. */
static uint32_t make_clip(uint8_t *out, bool rotated)
{
  clip_header_t h = { .magic = 0x42555457u, .version = 1, .header_bytes = 32, .width = 128, .height = 128,
                      .frames = FRAMES, .period = 16384, .loop_start = 1, .flags = rotated, .table = 32 };
  uint32_t at = 32 + 8 * (FRAMES + 1);
  for (int i = 0; i <= FRAMES; i++) {
    clip_entry_t e = { .offset = at, .lines = 128 };
    memcpy(out + 32 + 8 * i, &e, 8);
    int shown = i == FRAMES ? 1 : i;
    out[at++] = 1;
    for (int y = 0; y < 128; y++) {
      uint8_t *line = out + at;
      memset(line, 0, 18);
      line[0] = (uint8_t)(y + 1);
      for (int x = 0; x < 128; x++) {
        bool white = rotated ? picture(shown, 127 - x, 127 - y) : picture(shown, x, y);
        line[1 + x / 8] |= (uint8_t)(white << (x % 8));
      }
      at += 18;
    }
    out[at++] = 0;
  }
  h.total_bytes = at;
  h.crc32 = crc32(out + 32, at - 32);
  memcpy(out, &h, 32);
  while (at % 4) {
    out[at++] = 0xFF;
  }
  return at;
}

/* The frame the viewer sees, or -1. */
static int clip_frame(void)
{
  for (int i = 0; i < FRAMES; i++) {
    bool same = panel_on;
    for (int k = 0; k < 128 * 128 && same; k++) {
      same = seen(k % 128, k / 128) == picture(i, k % 128, k / 128);
    }
    if (same) {
      return i;
    }
  }
  return -1;
}

/* The black square is only at the top left, the gradient dark on the left. */
static bool test_pattern_seen(void)
{
  return panel_on && !seen(10, 10) && !seen(26, 26) && seen(117, 117) && !seen(0, 64) && !seen(6, 40)
         && seen(120, 40);
}

#if BOARD_WEARABLE
static bool loading_screen_seen(void)
{
  return panel_on && !seen(64, 30) && !seen(63, 66) && seen(40, 30) && !seen(11, 92) && seen(20, 92)
         && seen(64, 10) && seen(64, 120);
}
#endif

static uint8_t clip_a[CLIP_MAX_BYTES];
static uint32_t clip_size;

static void store_clip(bool rotated)
{
  clip_size = make_clip(clip_a, rotated);
  memcpy(sim_clip, clip_a, clip_size);
}

/* ---- What can happen to the device ---- */

static void at_rest(double mg[3])
{
  mg[0] = 0;
  mg[1] = 0;
  mg[2] = -1000;
}

static void nothing(void) {}

static bool at(double seconds)
{
  return now >= S(seconds) && now - S(seconds) < STEP;
}

static void press(uint32_t which, double from, double seconds)
{
  if (at(from)) {
    button(which, true);
  }
  if (at(from + seconds)) {
    button(which, false);
  }
}

/* ---- Tests for both boards ---- */

static void shows_test_pattern(void) { CHECK(test_pattern_seen() && updates == 1); }

static void frames_seen_script(void)
{
  static int last = -1;
  if (now % S(0.25) < STEP && now > S(1)) {
    int i = clip_frame();
    CHECK(i >= 0);
    CHECK(last < 0 || i == last || i == (last == 1 ? 2 : 1)); /* loops over frames 1 and 2 */
    last = i;
  }
}
static void has_played(void) { CHECK(clip_frame() >= 0 && updates > 10); }
static void setup_clip_upright(void) { store_clip(false); }
static void setup_clip_rotated(void) { store_clip(true); }
static void setup_clip_damaged(void) { store_clip(false); sim_clip[500] ^= 1; }
static void setup_clip_unknown_flag(void) { store_clip(false); sim_clip[26] = 2; }
static void setup_wrap(void) { store_clip(false); clock_offset = 0u - (uint32_t)S(5); }

static void prepare_upload(void) { clip_size = make_clip(clip_a, BOARD_UPSIDE_DOWN); }
static void load_script(void)
{
  if (at(2)) {
    pc_load(clip_a, clip_size, UINT32_MAX);
  }
}
static void has_loaded(void)
{
  CHECK(pc.finished && pc.end_status == 0 && clip_frame() >= 0);
  CHECK(pc.hello == (CLIP_MAX_BYTES | (BOARD_UPSIDE_DOWN ? 1u << 31 : 0)));
}

static void prepare_interrupted(void) { store_clip(false); clip_size = make_clip(clip_a, true); }
static void interrupted_script(void)
{
  if (at(2)) {
    pc_load(clip_a, clip_size, 4096);
  }
  CHECK(now < S(3) || now > S(4) || !pc.active);
}

static void too_large_script(void)
{
  if (at(2)) {
    pc.active = true;
    pc.sent = CLIP_MAX_BYTES;
    pc.stop_at = 0; /* only hello */
    request('H', 1, NULL, 0);
  }
  if (at(2.5)) {
    pc.active = false;
    static uint8_t data[4];
    request('D', CLIP_MAX_BYTES, data, 4); /* would be past the end; flash_write_block() checks too */
  }
}

static void noise_script(void)
{
  if (now % S(3) < STEP) {
    line_send("\x00\xA5zz", 4);
  }
}

static void game_script(void)
{
  press(BUTTON_0, 2, 1.8);
  CHECK(now < S(5) || now > S(60) || in_game());
}
static void back_to_video(void) { CHECK(game_steps > 3 && !in_game() && clip_frame() >= 0); }

static void game_buttons_script(void)
{
  press(BUTTON_0, 2, 1.8);
  if (at(4)) {
    CHECK(game_inputs == 0);
  }
  press(BUTTON_0, 5, 0.2);
  if (at(5.5)) {
    CHECK(game_inputs == IN_ROTATE);
  }
  press(BUTTON_1, 6, 0.2);
  if (at(6.5)) {
    CHECK(game_inputs == (IN_ROTATE | IN_DROP));
  }
  press(BUTTON_0, 7, 1.8); /* holding leaves the game */
}

#if !BOARD_WEARABLE

static void slider_script(void)
{
  press(BUTTON_0, 2, 1.8);
  slider = now > S(5) && now < S(5.2) ? -1 : now > S(6) && now < S(6.2) ? 1 : 0;
  if (at(5.5)) {
    CHECK(game_inputs == IN_LEFT);
  }
}
static void moved_both_ways(void) { CHECK(game_inputs == (IN_LEFT | IN_RIGHT)); }

#else /* ---- Tests for our own board ---- */

static double tilt_deg;
static void tilted(double mg[3])
{
  /* In the hand, upright; the right side goes down by tilt_deg. +x points down, +y to the left. */
  mg[0] = -900 * cos(tilt_deg * 0.0174533);
  mg[1] = 900 * sin(tilt_deg * 0.0174533);
  mg[2] = 430;
}
static void tilt_script(void)
{
  press(BUTTON_0, 2, 1.8);
  tilt_deg = now > S(5) && now < S(6) ? 25 : now > S(8) && now < S(9) ? -25 : 5;
  if (at(4.9)) {
    CHECK(in_game() && game_inputs == 0);
  }
  if (at(7)) {
    CHECK(game_inputs == IN_RIGHT);
    game_inputs = 0;
  }
}
/* Put away in the game, at an angle: after a minute the video, and off later. */
static void put_away_script(void)
{
  press(BUTTON_0, 2, 1.8);
  tilt_deg = now > S(10) ? 25 : 5;
  if (at(60)) {
    CHECK(in_game());
  }
  if (at(75)) {
    CHECK(!in_game() && clip_frame() >= 0);
  }
}
/* Tilting now and then is playing. */
static void playing_script(void)
{
  press(BUTTON_0, 2, 1.8);
  tilt_deg = now / S(40) % 2 ? 25 : -25;
}
static void still_playing(void) { CHECK(in_game()); }
static void moved_left(void) { CHECK(game_inputs == IN_LEFT && in_game()); }

/* Lying still: off after about five minutes, then woken in different ways. */
static bool is_off(void) { return !panel_on; }

static void off_check(void)
{
  CHECK(now > S(295) || panel_on);
  if (at(340)) {
    CHECK(is_off());
  }
}

static void shake_later(double mg[3])
{
  at_rest(mg);
  if (now > S(400) && now < S(402.5)) {
    mg[1] += 2200 * sin((double)now / 32768 * 6.2832 * 4.5);
  }
}
static void switched_on(void) { CHECK(clip_frame() >= 0); }

static void push_later(double mg[3]) /* picked up, turned and put down again every 20 s */
{
  at_rest(mg);
  if (now > S(400) && now % S(40) > S(20)) {
    mg[0] = 1000;
    mg[2] = 0;
  }
}
static void still_off(void) { CHECK(is_off()); }

static void wake_a_script(void)
{
  off_check();
  press(BUTTON_1, 400, 0.2);
  CHECK(now < S(401) || now > S(409) || is_off());
  press(BUTTON_0, 410, 0.2);
}
static void on_not_in_game(void) { CHECK(clip_frame() >= 0 && game_steps == 0); }

static void wake_serial_script(void)
{
  off_check();
  if (at(400)) {
    line_send("\x13", 1);
  }
  if (at(403)) {
    CHECK(is_off()); /* only noise */
  }
  if (at(410)) {
    pc_load(clip_a, clip_size, UINT32_MAX);
  }
}

static void worn(double mg[3]) /* the head turns or nods now and then */
{
  double nod = now / S(100) % 2 ? 0.2 : 0;
  mg[0] = 1000 * cos(nod);
  mg[1] = 0;
  mg[2] = 1000 * sin(nod);
}
static void stays_on_script(void) { CHECK(panel_on); }

static void taken_off(double mg[3]) /* worn for ten minutes, then flat on a table */
{
  if (now < S(600)) {
    worn(mg);
  } else {
    at_rest(mg);
  }
}
static void taken_off_script(void)
{
  CHECK(now > S(600) || panel_on);
}

static void hold_off_script(void) { press(BUTTON_0, 2, 1.8); }

static void setup_missing(void) { store_clip(true); sensor.missing = true; }
static void missing_script(void)
{
  CHECK(now > S(900) || panel_on); /* never switches off by itself */
  press(BUTTON_0, 900, 1.8);
  if (at(903)) {
    CHECK(in_game() && game_inputs == 0);
  }
  press(BUTTON_0, 904, 0.2);
  press(BUTTON_1, 905, 0.2);
  press(BUTTON_1, 906, 0.6);
  if (at(907)) {
    CHECK(game_inputs == (IN_LEFT | IN_RIGHT | IN_ROTATE));
  }
  press(BUTTON_0, 907.1, 0.3);
  press(BUTTON_1, 907.2, 0.3);
  if (at(908)) {
    CHECK(game_inputs == (IN_LEFT | IN_RIGHT | IN_ROTATE | IN_DROP));
  }
  press(BUTTON_0, 910, 1.8); /* off */
  CHECK(now < S(912) || now > S(1199) || is_off());
  press(BUTTON_0, 1200, 0.2);
}

static void failing_script(void)
{
  if (at(100)) {
    sensor.missing = true;
  }
  press(BUTTON_0, 700, 1.8);
  press(BUTTON_1, 704, 0.2);
  if (at(705)) {
    CHECK(game_inputs == IN_RIGHT);
    sensor.missing = false; /* a loose contact: found again when the video starts */
  }
}

/* It hangs while in use: the next mode restarts it, and tilting works. */
static void hang_script(void)
{
  if (at(1)) {
    CHECK(supply.starts == 1);
    supply.hung = true;
  }
  press(BUTTON_0, 40, 1.8);
  if (at(43)) {
    CHECK(in_game() && supply.starts == 2 && motion_available());
  }
}

static void setup_hung(void) { store_clip(true); supply.hung = true; }
static void hang_free_script(void)
{
  if (at(1)) {
    CHECK(motion_available());
  }
}
static void done(void) {}

/* It fails once during the video. The device must still switch off when it lies still. */
static void hang_in_video_script(void)
{
  if (at(100)) {
    supply.hung = true;
  }
  if (at(200)) {
    CHECK(supply.starts == 2 && motion_available() && panel_on);
  }
}

/* Without a sensor the attempts stay rare: two at the start, one after 30 s, then one every 5 minutes. */
static void retries_script(void)
{
  if (at(899)) {
    CHECK(supply.starts == 5 && panel_on);
  }
}

/* Pressing a button while the sensor starts isn't forgotten. */
static void early_press_script(void)
{
  CHECK(now < S(0.05) || supply.starts == 1);
  press(BUTTON_0, 0.025, 1.8);
  if (at(2.5)) {
    CHECK(in_game());
  }
}

static void setup_stuck(void) { store_clip(true); sensor.stuck = true; }
static void setup_stuck_off(void) { store_clip(true); }
static void stuck_script(void)
{
  off_check();
  static unsigned before;
  if (at(350)) {
    sensor.stuck = true;
    before = sensor.measurements;
  }
  if (at(949)) {
    CHECK(is_off());
    CHECK(sensor.measurements - before > 20 && sensor.measurements - before < 70);
  }
}

static void setup_safe(void) { store_clip(false); clip_size = make_clip(clip_a, true); down = BUTTON_0; }
static void safe_script(void)
{
  if (at(5)) {
    button(BUTTON_0, false);
  }
  press(BUTTON_0, 8, 2); /* no game either */
  if (now > S(1) && now < S(700) && (now < S(650) || now > S(655)) && now % S(1) < STEP) {
    CHECK(loading_screen_seen() && stays_awake && game_steps == 0);
  }
  if (at(650)) {
    pc_load(clip_a, clip_size, 2048); /* unplugged too early: keeps waiting */
  }
  if (at(700)) {
    pc_load(clip_a, clip_size, UINT32_MAX);
  }
}
static void left_safe_mode(void) { CHECK(pc.finished && clip_frame() >= 0 && !stays_awake && game_steps == 0); }

#endif

typedef struct {
  const char *name;
  void (*setup)(void);
  void (*script)(void);
  void (*motion)(double mg[3]);
  double seconds;
  void (*finish)(void);
} test_t;

static const test_t tests[] = {
  { "no clip", nothing, nothing, at_rest, 100, shows_test_pattern },
  { "damaged clip", setup_clip_damaged, nothing, at_rest, 10, shows_test_pattern },
  { "clip with an unknown flag", setup_clip_unknown_flag, nothing, at_rest, 10, shows_test_pattern },
  { "upright clip", setup_clip_upright, frames_seen_script, at_rest, 20, has_played },
  { "rotated clip", setup_clip_rotated, frames_seen_script, at_rest, 20, has_played },
  { "clock wraps", setup_wrap, frames_seen_script, at_rest, 20, has_played },
  { "load", prepare_upload, load_script, at_rest, 10, has_loaded },
  { "interrupted load", prepare_interrupted, interrupted_script, at_rest, 20, NULL },
  { "block past the end", setup_clip_upright, too_large_script, at_rest, 10, has_played },
  { "noise on the serial line", setup_clip_upright, noise_script, at_rest, 60, has_played },
  { "game and back after a minute", setup_clip_upright, game_script, at_rest, 80, back_to_video },
  { "buttons in the game", setup_clip_upright, game_buttons_script, at_rest, 12, back_to_video },
#if !BOARD_WEARABLE
  { "slider", setup_clip_upright, slider_script, at_rest, 10, moved_both_ways },
#else
  { "tilt", setup_clip_rotated, tilt_script, tilted, 9.5, moved_left },
  { "game put away at an angle", setup_clip_rotated, put_away_script, tilted, 500, still_off },
  { "long game by tilting", setup_clip_rotated, playing_script, tilted, 200, still_playing },
  { "off, woken by a shake", setup_clip_rotated, off_check, shake_later, 403.5, switched_on },
  { "off, moved but not shaken", setup_clip_rotated, off_check, push_later, 1500, still_off },
  { "off, woken by button A", setup_clip_rotated, wake_a_script, at_rest, 415, on_not_in_game },
  { "off, woken by the PC", prepare_upload, wake_serial_script, at_rest, 420, has_loaded },
  { "stays on while worn", setup_clip_rotated, stays_on_script, worn, 1500, has_played },
  { "off after being taken off", setup_clip_rotated, taken_off_script, taken_off, 1000, still_off },
  { "test pattern goes off too", nothing, off_check, at_rest, 400, still_off },
  { "game, then off", setup_clip_rotated, hold_off_script, at_rest, 420, still_off },
  { "no motion sensor", setup_missing, missing_script, at_rest, 1210, back_to_video },
  { "motion sensor fails", setup_clip_rotated, failing_script, at_rest, 1300, still_off },
  { "sensor hangs", setup_clip_rotated, hang_script, at_rest, 44, done },
  { "sensor hangs in the video", setup_clip_rotated, hang_in_video_script, at_rest, 560, still_off },
  { "attempts without a sensor", setup_missing, retries_script, at_rest, 900, has_played },
  { "sensor hangs at the start", setup_hung, hang_free_script, at_rest, 20, has_played },
  { "button during the start", setup_clip_rotated, early_press_script, at_rest, 3, done },
  { "sensor reports false motion", setup_stuck_off, stuck_script, at_rest, 950, still_off },
  { "sensor always reports motion", setup_stuck, stays_on_script, at_rest, 900, has_played },
  { "safe mode", setup_safe, safe_script, at_rest, 720, left_safe_mode },
#endif
};

static void interrupted_finish(void)
{
  CHECK(test_pattern_seen());
}

int main(int argc, char **argv)
{
  int failed = 0, count = 0;
  for (size_t i = 0; i < sizeof tests / sizeof tests[0]; i++) {
    const test_t *t = &tests[i];
    if (argc > 1 && strcmp(argv[1], t->name) != 0) {
      continue;
    }
    count++;
    fflush(NULL);
    pid_t child = fork(); /* every test starts from a reset */
    CHECK(child >= 0);
    if (child == 0) {
      memset(sim_clip, 0xFF, sizeof sim_clip);
      t->setup();
      script = t->script;
      motion = t->motion;
      finish = t->finish ? t->finish : interrupted_finish;
      end = S(t->seconds);
      app_main();
      _exit(1);
    }
    int status;
    CHECK(waitpid(child, &status, 0) == child);
    if (status != 0) {
      printf("FAILED: %s\n", t->name);
      failed++;
    }
  }
  printf("%d tests, %d failed\n", count, failed);
  return failed != 0 || count == 0;
}
