#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Accelerometer LIS2DW12 on I2C. All functions return false if it doesn't answer. */

/* To restart it, its supply must be below 100 mV for 10 ms; the rest is for its capacitors to discharge.
 * It answers at most 20 ms after the supply is back. */
#define LIS2DW12_OFF_MS 15u
#define LIS2DW12_START_MS 25u

/* Resets the sensor and checks that it is one. Leaves it in power-down (50 nA). */
bool lis2dw12_init(void);

/* Motion detection with 1.6 samples per second (0.38 uA). A high-pass filter removes gravity and must
 * settle first, so it takes two steps: start, then arm it after LIS2DW12_SETTLE_MS. From then on INT1
 * goes high when any axis changes by more than the threshold from one sample to the next. */
#define LIS2DW12_SETTLE_MS 1500u
bool lis2dw12_watch_start(void);
bool lis2dw12_watch_arm(uint16_t threshold_mg);

/* Whether there was motion since the last call. Releases INT1 with the next sample. */
bool lis2dw12_watch_read(bool *moved);

/* Continuous measurement, 50 samples per second (3 uA). Valid after LIS2DW12_VALID_MS. */
#define LIS2DW12_VALID_MS 40u
bool lis2dw12_measure(void);
bool lis2dw12_read(int16_t mg[3]);
