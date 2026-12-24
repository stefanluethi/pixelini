#include "clip.h"
#include "games/tetris.h"
#include "input.h"
#include "loader.h"
#include "memlcd.h"
#include "power.h"
#include "serial.h"
#include "ticks.h"
#include <stdbool.h>
#include <stddef.h>

static uint8_t frame[LCD_UPDATE_BYTES(LCD_H)] __attribute__((aligned(2)));

/* 4x4 Bayer matrix: the ordered dithering planned for video. */
static const uint8_t bayer[4][4] = {
  { 0, 8, 2, 10 }, { 12, 4, 14, 6 }, { 3, 11, 1, 9 }, { 15, 7, 13, 5 },
};

/* Returns true for white. Asymmetric on purpose, so a mirrored, rotated or
 * shifted image is obvious. */
static bool test_pattern(int x, int y)
{
  if (x == 0 || y == 0 || x == LCD_W - 1 || y == LCD_H - 1) {
    return false; /* 1 px border touching all four edges */
  }
  if (x < 4 || y < 4 || x >= LCD_W - 4 || y >= LCD_H - 4) {
    return true;
  }
  if (x < 28 && y < 28) {
    return false; /* solid square: top left */
  }
  if (y < 28) {
    return x < 64 ? (x & 1) : x < 96 ? (y & 1) : ((x ^ y) & 1); /* 1 px stripes, checkerboard */
  }
  if (y >= 32 && y < 64) {
    return (x - 4) * 17 / 120 > bayer[y & 3][x & 3]; /* gradient: black left, white right */
  }
  if (y >= 68) {
    int dx = x - 64, dy = y - 96, r2 = dx * dx + dy * dy;
    if (r2 < 26 * 26 && r2 >= 23 * 23) {
      return false; /* circle around a play symbol pointing right */
    }
    int ady = dy < 0 ? -dy : dy;
    return !(dx >= -8 && dx <= 14 && ady * 22 <= (14 - dx) * 13);
  }
  return true;
}

static void draw(void)
{
  uint8_t *p = frame;
  *p++ = LCD_CMD_WRITE;
  for (int y = 0; y < LCD_H; y++) {
    *p++ = (uint8_t)(y + 1);
    for (int x = 0; x < LCD_W; x += 8) {
      uint8_t b = 0;
      for (int i = 0; i < 8; i++) {
        b |= (uint8_t)(test_pattern(x + i, y) << i);
      }
      *p++ = b;
    }
    *p++ = 0;
  }
  *p = 0;
}

/* Shows the test pattern until BTN0 is held or serial data arrives. */
static void show_test_pattern(void)
{
  draw();
  memlcd_send(frame, sizeof frame);
  for (;;) {
    ticks_sleep_until(ticks_now() + 0x40000000u);
    if (serial_requested()) {
      return;
    }
    if (input_take_long_press()) {
      input_take_presses();
      return;
    }
  }
}

#define MS(ms) ((uint32_t)(ms) * 32768u / 1000u)
#define SLIDER_POLL MS(40)
#define REPEAT_DELAY MS(280)
#define REPEAT_PERIOD MS(80)
#define IDLE_TIMEOUT MS(60000)

/* Touch slider: move, repeating while held. BTN0: rotate. BTN1: drop.
 * Holding BTN0, or a minute without input, goes back to the video. */
static void play_tetris(void)
{
  static bool started;
  if (!started) {
    tetris_init(ticks_now());
    started = true;
  }
  memlcd_send(frame, tetris_render(frame, true));
  slider_start();

  uint32_t last_step = ticks_now(), last_input = last_step, repeat_at = 0;
  uint32_t step_due = last_step;
  int held = 0;
  for (;;) {
    ticks_sleep_until(ticks_now() + SLIDER_POLL);
    if (serial_requested() || input_take_long_press()) {
      break;
    }
    uint32_t inputs = 0;
    uint32_t pressed = input_take_presses();
    if (pressed & BUTTON_0) {
      inputs |= IN_ROTATE;
    }
    if (pressed & BUTTON_1) {
      inputs |= IN_DROP;
    }
    int side = slider_read();
    uint32_t now = ticks_now();
    if (side && (side != held || (int32_t)(now - repeat_at) >= 0)) {
      inputs |= side < 0 ? IN_LEFT : IN_RIGHT;
      repeat_at = now + (side != held ? REPEAT_DELAY : REPEAT_PERIOD);
    }
    held = side;
    if (inputs) {
      last_input = now;
    } else if (now - last_input > IDLE_TIMEOUT) {
      break;
    }
    if (inputs || (int32_t)(now - step_due) >= 0) {
      uint32_t ms = (now - last_step) * 125u / 4096u; /* ticks to ms, rounded down */
      last_step += ms * 4096u / 125u;
      uint32_t next = tetris_step(inputs, ms);
      step_due = now + (next > 10000u ? MS(10000) : MS(next));
      size_t n = tetris_render(frame, false);
      if (n) {
        memlcd_send(frame, n);
      }
    }
  }
  slider_stop();
  input_take_presses();
}

int main(void)
{
  power_init();
  ticks_init();
  memlcd_init();
  input_init();
  serial_init();

  const clip_header_t *clip = clip_open();
  bool game = false;
  for (;;) {
    if (game) {
      play_tetris();
    } else if (clip) {
      clip_play(clip);
    } else {
      show_test_pattern();
    }
    if (!serial_requested()) {
      game = !game;
    } else if (loader_run()) {
      clip = clip_open();
      game = false;
    }
  }
}
