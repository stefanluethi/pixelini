#ifndef GAMES_TETRIS_H
#define GAMES_TETRIS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "input.h"

/* Room that tetris_render needs in `out`: a complete screen. */
#define TETRIS_RENDER_MAX 2306u

/* Starts a new game. The same seed gives the same sequence of pieces. */
void tetris_init(uint32_t seed);

/* Advances the game by dt_ms, then applies the inputs (a mask of input_t) pressed since the last
 * call. Returns milliseconds until it needs calling again without input (UINT32_MAX = only on
 * input). */
uint32_t tetris_step(uint32_t inputs, uint32_t dt_ms);

/* Writes a display update holding only the lines changed since the last call, or all lines if `full`.
 * Use `full` whenever something else has drawn on the display. Returns the byte count, 0 if nothing
 * changed. */
size_t tetris_render(uint8_t *out, bool full);

#endif
