#include "motion.h"
#include "adxl367.h"
#include "board.h"
#include "gesture.h"
#include "i2c.h"
#include "ticks.h"

#define STILL_AFTER MS(5 * 60000)
#define STILL_CHECK MS(30000)
#define VIDEO_THRESHOLD_MG 100 /* an ear moves that much within minutes, a table doesn't */
#define SHAKE_THRESHOLD_MG 300

#define LOOK_SAMPLES (1000u / SHAKE_SAMPLE_MS)
#define LOOK_SAMPLES_MAX (3000u / SHAKE_SAMPLE_MS) /* as long as it keeps moving */

/* If the sensor reports motion again and again but there is none, wait longer before the next time,
 * so that a fault can't empty the battery. */
#define FALSE_ALARMS 3u
#define FALSE_ALARM_PAUSE MS(10000)

#define FOREVER 0x40000000u

static bool available;
static enum {
  IDLE,
  SETTLING, /* the sensor is finding its reference */
  WATCHING,
} state;
static uint16_t threshold;
static uint32_t arm_at;
static uint32_t last_motion, last_check;
static unsigned false_alarms;
static uint32_t tilt_valid_at;
static int tilt;

/* Anything the sensor doesn't answer to ends its use until the next mode starts. */
static bool ok(bool answered)
{
  if (!answered) {
    available = false;
    motion_pin_wake(false);
  }
  return answered;
}

/* Leaves a wake-up that comes meanwhile for the main loop, which would otherwise sleep over it. */
static void pause(uint32_t ticks)
{
  uint32_t until = ticks_now() + ticks;
  bool woken = false;
  while (!ticks_sleep_until(until)) {
    woken = true;
  }
  if (woken) {
    ticks_wake = true;
  }
}

/* Takes about 0.4 s if the sensor isn't in use yet. It may hang, for example after a change of the battery,
 * and then only comes back after some time without supply. */
static bool find(void)
{
  if (available) {
    return true;
  }
  i2c_power(false);
  pause(MS(ADXL367_OFF_MS));
  i2c_power(true);
  for (int i = 0; i < 3 && !available; i++) {
    pause(MS(ADXL367_START_MS));
    available = adxl367_init();
  }
  if (available) {
    pause(MS(2)); /* the reset takes 0.5 ms */
  }
  return available;
}

void motion_init(void)
{
  find();
}

bool motion_available(void)
{
  return available;
}

static void watch(uint16_t mg, uint32_t settle)
{
  motion_pin_wake(false);
  state = IDLE;
  threshold = mg;
  if (find() && ok(adxl367_watch_start())) {
    arm_at = ticks_now() + settle;
    state = SETTLING;
  }
}

/* True once the sensor is watching. */
static bool watching(void)
{
  if (available && state == SETTLING && (int32_t)(ticks_now() - arm_at) >= 0
      && ok(adxl367_watch_arm(threshold))) {
    state = WATCHING;
  }
  return available && state == WATCHING;
}

void motion_watch(void)
{
  watch(VIDEO_THRESHOLD_MG, MS(ADXL367_SETTLE_MS));
  last_motion = last_check = ticks_now();
}

/* The sensor could also report stillness itself, but it compares with the position it had when it
 * began to look. A device that is taken off and put on a table would then never count as still. So this
 * looks for motion instead, which renews the reference every time. */
bool motion_is_still(void)
{
  uint32_t now = ticks_now();
  if (!watching() || now - last_check < STILL_CHECK) {
    return false;
  }
  last_check = now;
  bool moved;
  if (!ok(adxl367_watch_read(&moved))) {
    return false;
  }
  if (moved) {
    last_motion = now;
  }
  return now - last_motion >= STILL_AFTER;
}

void motion_watch_shake(void)
{
  false_alarms = 0;
  watch(SHAKE_THRESHOLD_MG, MS(ADXL367_SETTLE_MS));
}

uint32_t motion_next_check(void)
{
  return available && state == SETTLING ? arm_at : ticks_now() + FOREVER;
}

/* Measures until the movement ends, but at least for a second. */
static bool look_closer(bool *moved)
{
  shake_t shake;
  shake_start(&shake);
  *moved = true; /* if disturbed: not known, so not a false alarm */
  uint32_t when = ticks_now() + MS(ADXL367_VALID_MS);
  if (!ok(adxl367_measure())) {
    return false;
  }
  for (uint32_t i = 0, last = 0; i < LOOK_SAMPLES_MAX && i - last < LOOK_SAMPLES; i++) {
    int16_t mg[3];
    if (!ticks_sleep_until(when) || !ok(adxl367_read(mg))) {
      return false;
    }
    when += MS(SHAKE_SAMPLE_MS);
    if (shake_step(&shake, mg)) {
      return true;
    }
    if (shake.moving) {
      last = i;
    }
  }
  *moved = shake.moved;
  return false;
}

bool motion_shaken(void)
{
  if (state == SETTLING && watching()) {
    motion_pin_wake(true);
  }
  if (!watching() || !motion_pin_high()) {
    return false;
  }
  motion_pin_wake(false);
  bool moved;
  if (look_closer(&moved)) {
    return true;
  }
  false_alarms = moved ? 0 : false_alarms + 1;
  watch(SHAKE_THRESHOLD_MG, false_alarms >= FALSE_ALARMS ? FALSE_ALARM_PAUSE : MS(ADXL367_SETTLE_MS));
  return false;
}

void motion_tilt_start(void)
{
  motion_pin_wake(false);
  state = IDLE;
  tilt = 0;
  if (find()) {
    ok(adxl367_measure());
  }
  tilt_valid_at = ticks_now() + MS(ADXL367_VALID_MS);
}

int motion_tilt(void)
{
  int16_t mg[3];
  if (!available || (int32_t)(ticks_now() - tilt_valid_at) < 0 || !ok(adxl367_read(mg))) {
    tilt = 0;
  } else {
    tilt = tilt_step(tilt, BOARD_RIGHT_DOWN_MG(mg));
  }
  return tilt;
}
