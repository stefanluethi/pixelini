#include "lis2dw12.h"
#include "i2c.h"
#include <stddef.h>

/* Registers and bits from the data sheet DS11811, rev. 9, and the application note AN5038, rev. 6. */
#define ADDRESS 0x19 /* SA0 is tied to the supply */

#define WHO_AM_I 0x0F /* 0x44 */
#define CTRL1 0x20
#define CTRL2 0x21
#define CTRL3 0x22
#define CTRL4_INT1 0x23
#define CTRL6 0x25
#define OUT_X_L 0x28
#define WAKE_UP_THS 0x34
#define WAKE_UP_SRC 0x38
#define CTRL7 0x3F

#define ID 0x44
#define POWER_DOWN 0x00
#define LOW_POWER_1_6_HZ 0x10 /* CTRL1: low-power mode 1, 12 bits */
#define LOW_POWER_50_HZ 0x40
#define SOFT_RESET 0x40       /* CTRL2; takes 5 us, less than the next transfer needs to begin */
#define WHOLE_SAMPLES 0x0C    /* CTRL2: BDU, and IF_ADD_INC as after reset */
#define LATCHED 0x10          /* CTRL3: LIR; works only while the event is routed to a pin */
#define INT1_WAKE_UP 0x20
#define RANGE_2G 0x00         /* CTRL6; high-pass filter at a quarter of the data rate */
#define RANGE_4G 0x10
#define INTERRUPTS 0x20       /* CTRL7: enabled, with the high-pass filter */
#define WAKE_UP 0x08          /* WAKE_UP_SRC: WU_IA */

/* 2 g / 64 = 31.25 mg per step, 6 bits */
#define THRESHOLD_MAX 0x3Fu

typedef struct {
  uint8_t reg, value;
} setting_t;

static bool write_all(const setting_t *s, size_t n)
{
  for (; n; n--, s++) {
    if (!i2c_write(ADDRESS, s->reg, s->value)) {
      return false;
    }
  }
  return true;
}

/* Every mode starts from the same state, without an old event in the latch. */
static bool restart(void)
{
  static const setting_t settings[] = {
    { CTRL1, POWER_DOWN },
    { CTRL2, SOFT_RESET },
    { CTRL2, WHOLE_SAMPLES },
  };
  return write_all(settings, sizeof settings / sizeof settings[0]);
}

bool lis2dw12_init(void)
{
  uint8_t id;
  return i2c_read(ADDRESS, WHO_AM_I, &id, 1) && id == ID && restart();
}

bool lis2dw12_watch_start(void)
{
  /* The filter's first output is gravity itself. The highest threshold, nearly 2 g, lets that pass. */
  static const setting_t settings[] = {
    { CTRL6, RANGE_2G },
    { CTRL3, LATCHED },
    { CTRL4_INT1, INT1_WAKE_UP },
    { WAKE_UP_THS, THRESHOLD_MAX },
    { CTRL7, INTERRUPTS },
    { CTRL1, LOW_POWER_1_6_HZ },
  };
  return restart() && write_all(settings, sizeof settings / sizeof settings[0]);
}

bool lis2dw12_watch_arm(uint16_t threshold_mg)
{
  uint32_t steps = (threshold_mg * 16u + 250u) / 500u;
  steps = steps < 1 ? 1 : steps > THRESHOLD_MAX ? THRESHOLD_MAX : steps;
  bool moved;
  return lis2dw12_watch_read(&moved) && i2c_write(ADDRESS, WAKE_UP_THS, (uint8_t)steps);
}

bool lis2dw12_watch_read(bool *moved)
{
  uint8_t source;
  if (!i2c_read(ADDRESS, WAKE_UP_SRC, &source, 1)) {
    return false;
  }
  *moved = source & WAKE_UP;
  return true;
}

bool lis2dw12_measure(void)
{
  return restart() && i2c_write(ADDRESS, CTRL6, RANGE_4G) && i2c_write(ADDRESS, CTRL1, LOW_POWER_50_HZ);
}

bool lis2dw12_read(int16_t mg[3])
{
  uint8_t raw[6];
  if (!i2c_read(ADDRESS, OUT_X_L, raw, sizeof raw)) {
    return false;
  }
  for (int i = 0; i < 3; i++) {
    /* 12 bits at the top of 16, 1.952 mg per step */
    int16_t value = (int16_t)(uint16_t)(raw[2 * i + 1] << 8 | raw[2 * i]);
    mg[i] = (int16_t)((int32_t)value * 122 / 1000);
  }
  return true;
}
