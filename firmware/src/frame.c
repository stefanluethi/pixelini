#include "frame.h"
#include "board.h"
#include <string.h>

uint8_t frame[LCD_UPDATE_BYTES(LCD_H)] __attribute__((aligned(4)));

/* Four bytes with all 32 bits in the opposite order. */
static uint32_t reversed(uint32_t v)
{
  v = ((v >> 1) & 0x55555555u) | ((v & 0x55555555u) << 1);
  v = ((v >> 2) & 0x33333333u) | ((v & 0x33333333u) << 2);
  v = ((v >> 4) & 0x0F0F0F0Fu) | ((v & 0x0F0F0F0Fu) << 4);
  return __builtin_bswap32(v);
}

/* Reads one line into `out`, turned round. */
static void turn_line(uint32_t out[4], const uint8_t *line)
{
  uint32_t in[4];
  memcpy(in, line + 1, sizeof in);
  for (int i = 0; i < 4; i++) {
    out[i] = reversed(in[3 - i]);
  }
}

void frame_rotate(uint8_t *update, size_t bytes)
{
  if (bytes < LCD_UPDATE_BYTES(1)) {
    return;
  }
  uint8_t *a = update + 1, *b = update + bytes - 1 - LCD_LINE_BYTES;
  for (; a <= b; a += LCD_LINE_BYTES, b -= LCD_LINE_BYTES) {
    uint32_t first[4], last[4];
    uint8_t first_address = a[0], last_address = b[0];
    turn_line(first, a);
    turn_line(last, b);
    a[0] = (uint8_t)(LCD_H + 1 - last_address);
    memcpy(a + 1, last, sizeof last);
    b[0] = (uint8_t)(LCD_H + 1 - first_address);
    memcpy(b + 1, first, sizeof first);
  }
}

void frame_draw(uint8_t *update, size_t bytes)
{
  if (BOARD_UPSIDE_DOWN) {
    frame_rotate(update, bytes);
  }
  memlcd_send(update, bytes);
}
