#include "board.h"
#include "clip.h"
#include "events.h"
#include "frame.h"
#include "games/tetris.h"
#include "gesture.h"
#include "input.h"
#include "loader.h"
#include "memlcd.h"
#include "motion.h"
#include "power.h"
#include "serial.h"
#include "ticks.h"
#include <stdbool.h>
#include <stddef.h>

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

#define FOREVER 0x40000000u

event_t events_take(void)
{
  if (serial_requested()) {
    return EVENT_SERIAL;
  }
  if (input_take_long_press()) {
    input_take_presses();
    return EVENT_HOLD;
  }
#if BOARD_WEARABLE
  if (motion_is_still()) {
    return EVENT_STILL;
  }
#endif
  return EVENT_NONE;
}

static event_t show_test_pattern(void)
{
  draw();
  frame_draw(frame, sizeof frame);
  for (;;) {
    ticks_sleep_until(ticks_now() + FOREVER);
    event_t event = events_take();
    if (event != EVENT_NONE) {
      return event;
    }
  }
}

#define INPUT_POLL MS(40)
#define IDLE_TIMEOUT MS(60000)

static repeat_t repeat;
#if BOARD_WEARABLE
static two_buttons_t two_buttons;
#endif

/* Slider or tilt: move, repeating while held. Button 0: rotate. Button 1: drop. `active`: the player did
 * something. Holding a direction doesn't count, as the device may just lie or hang at an angle. */
static uint32_t game_inputs(bool *active)
{
  uint32_t inputs = 0;
  uint32_t pressed = input_take_presses();
#if BOARD_WEARABLE
  if (!motion_available()) {
    inputs = two_buttons_step(&two_buttons, input_down(), ticks_now());
    *active = inputs != 0;
    return inputs;
  }
#endif
  if (pressed & BUTTON_0) {
    inputs |= IN_ROTATE;
  }
  if (pressed & BUTTON_1) {
    inputs |= IN_DROP;
  }
  int side = move_read();
  *active = pressed || side != repeat.held;
  if (repeat_step(&repeat, side, ticks_now())) {
    inputs |= side < 0 ? IN_LEFT : IN_RIGHT;
  }
  return inputs;
}

/* Runs until button 0 is held, or for a minute without input (EVENT_NONE). */
static event_t play_tetris(void)
{
  static bool started;
  if (!started) {
    tetris_init(ticks_now());
    started = true;
  }
  frame_draw(frame, tetris_render(frame, true));
  move_start();
  repeat = (repeat_t){ 0 };
#if BOARD_WEARABLE
  /* A button still held from before must not count as a tap. */
  two_buttons = (two_buttons_t){ .down = input_down(), .used = true };
#endif

  event_t event;
  uint32_t last_step = ticks_now(), last_input = last_step;
  uint32_t step_due = last_step;
  for (;;) {
    ticks_sleep_until(ticks_now() + INPUT_POLL);
    event = events_take();
    if (event != EVENT_NONE) {
      break;
    }
    bool active;
    uint32_t inputs = game_inputs(&active);
    uint32_t now = ticks_now();
    if (active) {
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
        frame_draw(frame, n);
      }
    }
  }
  move_stop();
  input_take_presses();
  return event;
}

#if BOARD_WEARABLE

/* Display off, until the device is shaken, button 0 is pressed (EVENT_NONE) or serial data arrives. */
static event_t stay_off(void)
{
  event_t event = EVENT_NONE;
  memlcd_power(false);
  input_take_presses();
  input_take_long_press();
  motion_watch_shake();
  for (;;) {
    if (motion_shaken()) {
      break;
    }
    if (serial_requested()) {
      event = EVENT_SERIAL;
      break;
    }
    if (input_take_presses() & BUTTON_0) {
      break;
    }
    ticks_sleep_until(motion_next_check());
  }
  memlcd_power(true);
  return event;
}

/* Button A held during a reset: doesn't touch the stored clip or the games, in case one of them is
 * the problem, and waits for a new clip. The debugger can always connect. */
static void safe_mode(void)
{
  power_stay_awake(true);
  loader_show_waiting();
  for (;;) {
    if (serial_requested()) {
      load_result_t result = loader_run();
      if (result == LOAD_DONE) {
        break;
      }
      if (result == LOAD_CHANGED) {
        loader_show_waiting();
      }
    }
    ticks_sleep_until(ticks_now() + FOREVER);
  }
  power_stay_awake(false);
  input_take_presses();
  input_take_long_press();
}

#endif

typedef enum { VIDEO, GAME, OFF } mode_t;

/* Where holding button 0 leads. */
static mode_t next_mode(mode_t mode)
{
  if (mode == VIDEO) {
    return GAME;
  }
#if BOARD_WEARABLE
  if (!motion_available()) {
    return OFF; /* it can't switch off by itself */
  }
#endif
  return VIDEO;
}

int main(void)
{
  power_init();
  ticks_init();
  memlcd_init();
  input_init();
  serial_init();
#if BOARD_WEARABLE
  if (input_down() & BUTTON_0) {
    safe_mode();
  }
  motion_init();
#endif

  const clip_header_t *clip = clip_open();
  mode_t mode = VIDEO;
  for (;;) {
    event_t event;
    switch (mode) {
      case GAME:
        event = play_tetris();
        break;
#if BOARD_WEARABLE
      case OFF:
        event = stay_off();
        break;
#endif
      default:
#if BOARD_WEARABLE
        motion_watch();
#endif
        event = clip ? clip_play(clip) : show_test_pattern();
    }
    switch (event) {
      case EVENT_SERIAL:
        if (loader_run() != LOAD_NOTHING) {
          clip = clip_open();
          mode = VIDEO;
        }
        break;
      case EVENT_HOLD:
        mode = next_mode(mode);
        break;
      case EVENT_STILL:
        mode = OFF;
        break;
      case EVENT_NONE:
        mode = VIDEO;
    }
  }
}
