#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Turns acceleration and buttons into deliberate commands. No hardware access, so it is tested on
 * the PC. Accelerations are in mg; times are in ticks of 1/32768 s. */

/* --- Shake: several quick changes of direction along one axis --- */

#define SHAKE_SAMPLE_MS 20u /* distance between the samples */

typedef struct {
  int32_t mean[3]; /* slow average, mostly gravity, in 1/16 mg */
  uint32_t count;
  struct {
    int8_t side;       /* of the last swing: -1, 1, or 0 before the first one */
    uint8_t changes;   /* quick changes of direction in a row */
    uint16_t since;    /* samples since the last swing began */
  } axis[3];
  bool moving; /* this sample differs clearly from the average */
  bool moved;  /* one of the samples did */
} shake_t;

void shake_start(shake_t *s);

/* Takes the next sample. True once it was a shake. */
bool shake_step(shake_t *s, const int16_t mg[3]);

/* --- Tilt, as a direction key --- */

/* `down_mg` is the part of gravity along the screen: positive if the right side is lower. `held` is
 * the last result. Returns -1 left, 1 right, 0 level. */
int tilt_step(int held, int32_t down_mg);

/* --- Repeating a direction while it is held --- */

typedef struct {
  int held;
  uint32_t at;
} repeat_t;

/* True if the piece should move by one column now. */
bool repeat_step(repeat_t *r, int side, uint32_t now);

/* --- Game with two buttons only, for a device without a working motion sensor --- */

typedef struct {
  uint32_t down;  /* buttons at the last call */
  uint32_t since; /* when button 1 went down */
  bool used;      /* the present press has already done something */
} two_buttons_t;

/* `down`: the buttons pressed at this moment, as in input.h. Returns a mask of input_t:
 * a tap on button 0 or 1 moves left or right, holding button 1 rotates, both together drop. */
uint32_t two_buttons_step(two_buttons_t *b, uint32_t down, uint32_t now);
