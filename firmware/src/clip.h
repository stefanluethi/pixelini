#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Clip file as described in docs/interfaces.md. */
#define CLIP_ADDRESS 0x00010000u
#define CLIP_MAX_BYTES 0x000F0000u

typedef struct {
  uint32_t magic;
  uint16_t version, header_bytes;
  uint32_t total_bytes, crc32;
  uint16_t width, height;
  uint16_t frames, period; /* period in 1/32768 s */
  uint16_t loop_start, reserved;
  uint32_t table;
} clip_header_t;

typedef struct {
  uint32_t offset;
  uint16_t lines, reserved;
} clip_entry_t;

/* Returns the clip in flash, or NULL if it is missing or damaged. */
const clip_header_t *clip_open(void);

/* zlib CRC-32. */
uint32_t crc32(const uint8_t *p, uint32_t n);

/* Plays the clip in an endless loop until BTN0 is held or serial
 * data arrives. Other input is ignored,
 * so hair or skin can't disturb it. */
void clip_play(const clip_header_t *clip);
