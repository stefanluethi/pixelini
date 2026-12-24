#include "adxl367.h"
#include "i2c.h"
#include <stddef.h>

/* Registers and bits from the data sheet, rev. 0. */
#define ADDRESS 0x1D /* ASEL is tied to ground */

#define DEVID_AD 0x00 /* 0xAD, 0x1D, 0xF7 */
#define STATUS 0x0B
#define XDATA_H 0x0E
#define SOFT_RESET 0x1F
#define THRESH_ACT_H 0x20
#define THRESH_ACT_L 0x21
#define TIME_ACT 0x22
#define ACT_INACT_CTL 0x27
#define INTMAP1_LOWER 0x2A
#define FILTER_CTL 0x2C
#define POWER_CTL 0x2D
#define TIMER_CTL 0x39

#define STATUS_ACT 0x10
#define RESET_CODE 0x52
#define ACT_REFERENCED 0x03
#define INT1_ACT 0x10
#define FILTER_4G_50HZ 0x62 /* range 01, I2C_HS as after reset, ODR 010 */
#define POWER_STANDBY 0x00
#define POWER_MEASURE 0x02
#define POWER_WAKEUP 0x08
#define WAKEUP_1_5_HZ 0xC0

#define CODES_PER_MG 2 /* in the 4 g range */
#define THRESHOLD_MAX 0x1FFF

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

/* 13 bits, split over two registers. */
static bool write_threshold(uint32_t codes)
{
  return i2c_write(ADDRESS, THRESH_ACT_H, (uint8_t)(codes >> 6))
         && i2c_write(ADDRESS, THRESH_ACT_L, (uint8_t)(codes << 2));
}

bool adxl367_init(void)
{
  uint8_t id[3];
  return i2c_read(ADDRESS, DEVID_AD, id, sizeof id) && id[0] == 0xAD && id[1] == 0x1D && id[2] == 0xF7
         && i2c_write(ADDRESS, SOFT_RESET, RESET_CODE);
}

bool adxl367_watch_start(void)
{
  /* Before it has a reference, the sensor compares with zero, and gravity alone would be motion.
   * So it starts with the highest threshold (4 g) and without the interrupt. */
  static const setting_t settings[] = {
    { POWER_CTL, POWER_STANDBY }, { INTMAP1_LOWER, 0 },
    { TIME_ACT, 0 },              { ACT_INACT_CTL, ACT_REFERENCED },
    { FILTER_CTL, FILTER_4G_50HZ }, { TIMER_CTL, WAKEUP_1_5_HZ },
  };
  return write_all(settings, sizeof settings / sizeof settings[0]) && write_threshold(THRESHOLD_MAX)
         && i2c_write(ADDRESS, POWER_CTL, POWER_WAKEUP | POWER_MEASURE);
}

bool adxl367_watch_arm(uint16_t threshold_mg)
{
  uint32_t codes = (uint32_t)threshold_mg * CODES_PER_MG;
  bool moved;
  return write_threshold(codes < THRESHOLD_MAX ? codes : THRESHOLD_MAX) && adxl367_watch_read(&moved)
         && i2c_write(ADDRESS, INTMAP1_LOWER, INT1_ACT);
}

bool adxl367_watch_read(bool *moved)
{
  uint8_t status;
  if (!i2c_read(ADDRESS, STATUS, &status, 1)) {
    return false;
  }
  *moved = status & STATUS_ACT;
  return true;
}

bool adxl367_measure(void)
{
  static const setting_t settings[] = {
    { POWER_CTL, POWER_STANDBY },
    { INTMAP1_LOWER, 0 },
    { ACT_INACT_CTL, 0 },
    { FILTER_CTL, FILTER_4G_50HZ },
    { POWER_CTL, POWER_MEASURE },
  };
  return write_all(settings, sizeof settings / sizeof settings[0]);
}

bool adxl367_read(int16_t mg[3])
{
  uint8_t raw[6];
  if (!i2c_read(ADDRESS, XDATA_H, raw, sizeof raw)) {
    return false;
  }
  for (int i = 0; i < 3; i++) {
    /* 14 bits at the top of 16; in the 4 g range that is 1/8 mg per step. */
    int16_t value = (int16_t)(uint16_t)(raw[2 * i] << 8 | raw[2 * i + 1]);
    mg[i] = (int16_t)(value / (4 * CODES_PER_MG));
  }
  return true;
}
