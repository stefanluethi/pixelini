#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Register access to a device with a 7-bit address. False if it doesn't answer or takes too long. */
void i2c_init(void);
bool i2c_write(uint8_t address, uint8_t reg, uint8_t value);
bool i2c_read(uint8_t address, uint8_t reg, uint8_t *data, uint8_t len);
