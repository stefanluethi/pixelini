#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Sharp LS013B7DH03, 128x128, 1 bit per pixel (1 = white).
 *
 * An update is one byte stream, sent LSB first while SCS is high:
 *   0x01 (write mode), n * { line address 1..128, 16 pixel bytes, 0x00 }, 0x00
 * Pixel x is bit (x % 8) of pixel byte (x / 8). Any subset of lines may be sent.
 * The size, 2 + 18n, is always even, which lets DMA move two bytes at a time. */
#define LCD_W 128
#define LCD_H 128
#define LCD_LINE_BYTES 18
#define LCD_UPDATE_BYTES(lines) (2u + LCD_LINE_BYTES * (lines))
#define LCD_CMD_WRITE 0x01

/* Call ticks_init() first. */
void memlcd_init(void);

/* Call after changing the core clock. */
void memlcd_set_clock(uint32_t hz);

/* Only if BOARD_WEARABLE. Switches the display and its supply on or off; it is on after memlcd_init().
 * The picture is lost, so draw a complete one afterwards. */
void memlcd_power(bool on);

/* Sends one prepared update by DMA, sleeping in EM1 meanwhile.
 * `data` may be in flash or RAM and must be 2-byte aligned. It is sent as it is; frame_draw()
 * takes care of the display's orientation. */
void memlcd_send(const void *data, size_t bytes);
