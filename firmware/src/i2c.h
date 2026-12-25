#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Supply of the bus and the sensor on it. Off holds the supply and both lines at 0 V. On also starts the
 * bus and takes about 1 ms. Call it with the slow clock (HFCLK_HZ). */
void i2c_power(bool on);

/* Register access to a device with a 7-bit address. False if it doesn't answer or takes too long. */
bool i2c_write(uint8_t address, uint8_t reg, uint8_t value);
bool i2c_read(uint8_t address, uint8_t reg, uint8_t *data, uint8_t len);
