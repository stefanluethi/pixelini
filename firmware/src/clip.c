#include "clip.h"
#include "board.h"
#include "crc.h"
#include "frame.h"
#include "memlcd.h"
#include "ticks.h"
#include <stddef.h>
#include <string.h>

#define CLIP_MAGIC 0x42555457u /* "WTUB" */

_Static_assert(sizeof(clip_header_t) == 32, "clip header layout");
_Static_assert(sizeof(clip_entry_t) == 8, "clip table layout");

static const uint8_t *bytes_at(const clip_header_t *c, uint32_t offset)
{
  return (const uint8_t *)c + offset;
}

const clip_header_t *clip_open(void)
{
  const clip_header_t *c = (const clip_header_t *)CLIP_ADDRESS;
  if (c->magic != CLIP_MAGIC || c->version != 1 || c->header_bytes != sizeof *c
      || c->width != LCD_W || c->height != LCD_H || c->frames == 0 || c->period < 546
      || (c->flags & ~CLIP_ROTATED) || c->loop_start >= c->frames || c->table != sizeof *c || c->total_bytes > CLIP_MAX_BYTES) {
    return NULL;
  }
  uint32_t data = c->table + (c->frames + 1u) * sizeof(clip_entry_t);
  if (c->total_bytes < data || crc32(bytes_at(c, 32), c->total_bytes - 32) != c->crc32) {
    return NULL;
  }
  const clip_entry_t *e = (const clip_entry_t *)(const void *)bytes_at(c, c->table);
  for (uint32_t i = 0; i <= c->frames; i++) {
    if (e[i].lines == 0) {
      continue;
    }
    uint32_t size = LCD_UPDATE_BYTES(e[i].lines);
    if (e[i].lines > LCD_H || (e[i].offset & 1) || e[i].offset < data
        || e[i].offset > c->total_bytes || size > c->total_bytes - e[i].offset) {
      return NULL;
    }
  }
  return e[0].lines == LCD_H ? c : NULL;
}

static void show(const clip_header_t *c, uint32_t i)
{
  const clip_entry_t *e = (const clip_entry_t *)(const void *)bytes_at(c, c->table) + i;
  if (e->lines == 0) {
    return;
  }
  const uint8_t *update = bytes_at(c, e->offset);
  uint32_t bytes = LCD_UPDATE_BYTES(e->lines);
  if ((c->flags & CLIP_ROTATED) != BOARD_UPSIDE_DOWN) {
    /* Made for a display mounted the other way up. */
    memcpy(frame, update, bytes);
    frame_rotate(frame, bytes);
    update = frame;
  }
  memlcd_send(update, bytes);
}

event_t clip_play(const clip_header_t *c)
{
  const clip_entry_t *e = (const clip_entry_t *)(const void *)bytes_at(c, c->table);
  show(c, 0);

  uint32_t when = ticks_now();
  uint32_t i = 0;
  for (;;) {
    /* Entry N shows frame L again, so entry L + 1 follows it. Unchanged frames
     * need no wake-up; the bound keeps an all-static clip from spinning here. */
    uint32_t skipped = 0;
    do {
      i = i == c->frames ? c->loop_start + 1u : i + 1u;
      when += c->period;
    } while (e[i].lines == 0 && ++skipped < 1000);
    for (bool due = false; !due;) {
      due = ticks_sleep_until(when);
      event_t event = events_take();
      if (event != EVENT_NONE) {
        return event;
      }
    }
    show(c, i);
  }
}
