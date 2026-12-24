#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Accelerometer ADXL367 on I2C. All functions return false if it doesn't answer. */

/* After a loss of supply it only starts reliably if the supply was below 50 mV for 300 ms and then took
 * at least 4 ms to rise. It answers 9 ms later. The rest of the time off is for its capacitors to discharge. */
#define ADXL367_OFF_MS 350u
#define ADXL367_START_MS 10u

/* Resets the sensor and checks that it is one. Leaves it in standby (40 nA). */
bool adxl367_init(void);

/* Motion detection in wake-up mode, 1.5 samples per second (0.18 uA). Compares with the position at
 * the start, so it takes two steps: start, then arm it after ADXL367_SETTLE_MS. From then on INT1 goes
 * high when any axis changes by more than the threshold. */
#define ADXL367_SETTLE_MS 1000u
bool adxl367_watch_start(void);
bool adxl367_watch_arm(uint16_t threshold_mg);

/* Whether there was motion since the last call. Takes the present position as the new reference
 * if so, and releases INT1. */
bool adxl367_watch_read(bool *moved);

/* Continuous measurement, 50 samples per second (about 0.9 uA). Valid after ADXL367_VALID_MS. */
#define ADXL367_VALID_MS 100u
bool adxl367_measure(void);
bool adxl367_read(int16_t mg[3]);
