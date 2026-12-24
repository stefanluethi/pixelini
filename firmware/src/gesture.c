#include "gesture.h"
#include "games/input.h"
#include "input.h"
#include "ticks.h"
#include <string.h>

/* A shake is about 3 to 8 swings per second. Steps are slower and lack the regular way back. */
#define SWING_MG 600
#define MOVING_MG 150
#define SWING_MIN 2u /* samples between two changes of direction: 40 ms ... */
#define SWING_MAX 9u /* ... to 180 ms */
#define CHANGES 4u

void shake_start(shake_t *s)
{
  memset(s, 0, sizeof *s);
}

bool shake_step(shake_t *s, const int16_t mg[3])
{
  bool shaken = false;
  s->moving = false;
  for (int i = 0; i < 3; i++) {
    if (s->count == 0) {
      s->mean[i] = mg[i] * 16;
    }
    int32_t change = mg[i] - s->mean[i] / 16;
    s->mean[i] += change; /* follows with a time constant of 16 samples */

    if (change > MOVING_MG || change < -MOVING_MG) {
      s->moving = true;
    }
    if (s->axis[i].since < UINT16_MAX) {
      s->axis[i].since++;
    }
    int side = change > SWING_MG ? 1 : change < -SWING_MG ? -1 : 0;
    if (side == 0 || side == s->axis[i].side) {
      continue;
    }
    bool quick = s->axis[i].side != 0 && s->axis[i].since >= SWING_MIN && s->axis[i].since <= SWING_MAX;
    s->axis[i].changes = quick ? (uint8_t)(s->axis[i].changes + 1) : 0;
    s->axis[i].side = (int8_t)side;
    s->axis[i].since = 0;
    if (s->axis[i].changes >= CHANGES) {
      s->axis[i].changes = CHANGES;
      shaken = true;
    }
  }
  s->count++;
  s->moved |= s->moving;
  return shaken;
}

/* 250 mg is a tilt of about 14 degrees, 150 mg about 9. */
#define TILT_ON_MG 250
#define TILT_OFF_MG 150

int tilt_step(int held, int32_t down_mg)
{
  int32_t right = held > 0 ? TILT_OFF_MG : TILT_ON_MG;
  int32_t left = held < 0 ? TILT_OFF_MG : TILT_ON_MG;
  return down_mg > right ? 1 : down_mg < -left ? -1 : 0;
}

#define REPEAT_DELAY MS(280)
#define REPEAT_PERIOD MS(80)

bool repeat_step(repeat_t *r, int side, uint32_t now)
{
  bool move = side && (side != r->held || (int32_t)(now - r->at) >= 0);
  if (move) {
    r->at = now + (side != r->held ? REPEAT_DELAY : REPEAT_PERIOD);
  }
  r->held = side;
  return move;
}

#define ROTATE_HOLD MS(350)

uint32_t two_buttons_step(two_buttons_t *b, uint32_t down, uint32_t now)
{
  uint32_t inputs = 0, pressed = down & ~b->down, released = b->down & ~down;
  if (pressed & BUTTON_1) {
    b->since = now;
  }
  if (!b->used) {
    if (down == (BUTTON_0 | BUTTON_1)) {
      inputs = IN_DROP;
    } else if (released & BUTTON_0) {
      inputs = IN_LEFT;
    } else if (released & BUTTON_1) {
      inputs = IN_RIGHT;
    } else if (down == BUTTON_1 && now - b->since >= ROTATE_HOLD) {
      inputs = IN_ROTATE;
    }
    b->used = inputs != 0;
  }
  if (down == 0) {
    b->used = false; /* the next press starts afresh */
  }
  b->down = down;
  return inputs;
}
