#include "check.h"
#include "games/input.h"
#include "gesture.h"
#include "input.h"
#include "ticks.h"
#include <math.h>

#define PI 3.14159265358979

/* Feeds two seconds of one motion on top of gravity. True if it counts as a shake. */
static bool shaken(double hz, double peak_mg, double along[3], double gravity[3], double phase)
{
  shake_t s;
  shake_start(&s);
  bool result = false;
  for (int i = 0; i < 100; i++) {
    int16_t mg[3];
    double a = peak_mg * sin(2 * PI * hz * i / 50 + phase);
    for (int k = 0; k < 3; k++) {
      double v = gravity[k] + a * along[k] + rand() % 21 - 10;
      mg[k] = (int16_t)(v > 4000 ? 4000 : v < -4000 ? -4000 : v);
    }
    result |= shake_step(&s, mg);
  }
  return result;
}

static void test_shake(void)
{
  double directions[][3] = { { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 }, { .7, .7, 0 } };
  double positions[][3] = { { 1000, 0, 0 }, { 0, 0, -1000 }, { 0, 700, 700 } };
  for (int d = 0; d < 4; d++) {
    for (int p = 0; p < 3; p++) {
      for (double phase = 0; phase < 6; phase += 0.5) {
        for (double hz = 3.5; hz <= 8; hz += 0.5) {
          CHECK(shaken(hz, 1500, directions[d], positions[p], phase));
          CHECK(shaken(hz, 3500, directions[d], positions[p], phase));
        }
        CHECK(!shaken(5, 400, directions[d], positions[p], phase));   /* too weak */
        CHECK(!shaken(1, 1500, directions[d], positions[p], phase));  /* slow swinging */
        CHECK(!shaken(2, 1200, directions[d], positions[p], phase));  /* walking */
        CHECK(!shaken(25, 3000, directions[d], positions[p], phase)); /* a phone vibrating */
      }
    }
  }
}

static void test_not_a_shake(void)
{
  /* Lying still, picked up and turned, put down with a knock, falling. */
  shake_t s;
  int16_t down[3] = { 0, 0, 1000 }, up[3] = { 1000, 0, 0 }, knock[3] = { 300, -4000, 4000 }, fall[3] = { 0 };
  shake_start(&s);
  for (int i = 0; i < 100; i++) {
    CHECK(!shake_step(&s, down));
  }
  CHECK(!s.moved);
  CHECK(!shake_step(&s, up) && s.moving && s.moved);
  for (int i = 0; i < 100; i++) {
    CHECK(!shake_step(&s, up));
  }
  CHECK(!s.moving && s.moved);
  for (int i = 0; i < 100; i++) {
    CHECK(!shake_step(&s, i == 20 ? knock : i > 60 ? fall : up));
  }
}

static void test_tilt(void)
{
  int held = 0;
  static const struct {
    int mg, result;
  } steps[] = { { 0, 0 },     { 240, 0 },    { 260, 1 },  { 160, 1 },  { 140, 0 },  { 240, 0 },
                { 1000, 1 },  { -140, 0 },   { -260, -1 }, { -160, -1 }, { -140, 0 }, { 300, 1 },
                { -300, -1 }, { 300, 1 } };
  for (size_t i = 0; i < sizeof steps / sizeof steps[0]; i++) {
    held = tilt_step(held, steps[i].mg);
    CHECK(held == steps[i].result);
  }
}

static void test_repeat(void)
{
  repeat_t r = { 0 };
  int moves = 0;
  uint32_t start = 0xFFFFF000u; /* the clock wraps on the way */
  CHECK(!repeat_step(&r, 0, start));
  for (uint32_t t = 0; t <= MS(1000); t += MS(10)) {
    moves += repeat_step(&r, 1, start + t);
    CHECK(t >= MS(280) || moves == 1);
  }
  CHECK(moves >= 9 && moves <= 11); /* one, then after 280 ms every 80 ms */
  CHECK(repeat_step(&r, -1, start + MS(1000)));
  CHECK(!repeat_step(&r, 0, start + MS(1040)));
  CHECK(repeat_step(&r, -1, start + MS(1080)));
}

static uint32_t play(two_buttons_t *b, const uint32_t *down, int n)
{
  static uint32_t now = 0xFFFFF000u;
  uint32_t all = 0;
  for (int i = 0; i < n; i++) {
    uint32_t inputs = two_buttons_step(b, down[i], now += MS(40));
    CHECK(!(inputs & all)); /* everything only once per press */
    all |= inputs;
  }
  return all;
}

static void test_two_buttons(void)
{
  two_buttons_t b = { 0 };
  enum { A = BUTTON_0, B = BUTTON_1, AB = A | B };
#define PLAY(...) play(&b, (const uint32_t[]){ __VA_ARGS__ }, sizeof((const uint32_t[]){ __VA_ARGS__ }) / 4)
  CHECK(PLAY(0, A, A, 0) == IN_LEFT);
  CHECK(PLAY(0, B, B, 0) == IN_RIGHT);
  CHECK(PLAY(B, B, B, B, B, B, B, B, B, B, B, B, B, B, B, 0, 0) == IN_ROTATE);
  CHECK(PLAY(A, AB, AB, B, B, 0) == IN_DROP);
  CHECK(PLAY(B, AB, AB, A, 0) == IN_DROP);
  CHECK(PLAY(AB, AB, 0) == IN_DROP);
  CHECK(PLAY(A, 0) == IN_LEFT);
  /* A button held since before the game does nothing until it is released. */
  b = (two_buttons_t){ .down = A, .used = true };
  CHECK(PLAY(A, A, 0, 0) == 0);
  CHECK(PLAY(A, 0) == IN_LEFT);
}

int main(void)
{
  srand(1);
  test_shake();
  test_not_a_shake();
  test_tilt();
  test_repeat();
  test_two_buttons();
  puts("all passed");
  return 0;
}
