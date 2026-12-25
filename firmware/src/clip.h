#pragma once
#include "events.h"
#include <stdint.h>

/* Clip file as described in docs/interfaces.md. Its place in flash is in board.h. */

typedef struct {
  uint32_t magic;
  uint16_t version, header_bytes;
  uint32_t total_bytes, crc32;
  uint16_t width, height;
  uint16_t frames, period; /* period in 1/32768 s */
  uint16_t loop_start, flags;
  uint32_t table;
} clip_header_t;

/* Flag: all display updates are rotated by 180 degrees. */
#define CLIP_ROTATED 1u

typedef struct {
  uint32_t offset;
  uint16_t lines, reserved;
} clip_entry_t;

/* Returns the clip in flash, or NULL if it is missing or damaged. */
const clip_header_t *clip_open(void);

/* Plays the clip in an endless loop until something else is to be done, and returns
 * that. Short presses are ignored, so hair or skin can't disturb it. */
event_t clip_play(const clip_header_t *clip);
