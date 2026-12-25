#pragma once
#include "memlcd.h"
#include <stddef.h>
#include <stdint.h>

/* Display updates in RAM, and the direction the display is mounted in. */

/* One complete screen, shared by everything that draws. Only valid until the next call. */
extern uint8_t frame[LCD_UPDATE_BYTES(LCD_H)];

/* Rotates a display update by 180 degrees in place, as described in docs/interfaces.md. */
void frame_rotate(uint8_t *update, size_t bytes);

/* Shows an upright update. It is rotated in place first if the board needs that. */
void frame_draw(uint8_t *update, size_t bytes);
