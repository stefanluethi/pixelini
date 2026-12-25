#include "check.h"
#include "frame.h"
#include <string.h>

static uint8_t sent[LCD_UPDATE_BYTES(LCD_H)];
static size_t sent_bytes;

void memlcd_send(const void *data, size_t bytes)
{
  memcpy(sent, data, bytes);
  sent_bytes = bytes;
}

/* The definition in docs/interfaces.md, pixel by pixel. */
static void apply(bool screen[LCD_H][LCD_W], const uint8_t *update, size_t bytes)
{
  CHECK((bytes - 2) % 18 == 0 && update[0] == 1 && update[bytes - 1] == 0);
  int last = 0;
  for (const uint8_t *p = update + 1; p < update + bytes - 1; p += 18) {
    CHECK(p[0] > last && p[0] <= 128 && p[17] == 0);
    last = p[0];
    for (int x = 0; x < 128; x++) {
      screen[p[0] - 1][x] = (p[1 + x / 8] >> (x % 8)) & 1;
    }
  }
}

int main(void)
{
  srand(1);
  for (int round = 0; round < 500; round++) {
    uint8_t update[sizeof sent] = { 1 }, original[sizeof sent];
    int lines = 0, percent = round == 0 ? 100 : rand() % 100;
    for (int y = 1; y <= 128; y++) {
      if (rand() % 100 < percent) {
        uint8_t *p = update + 1 + 18 * lines++;
        p[0] = (uint8_t)y;
        for (int i = 1; i <= 16; i++) {
          p[i] = (uint8_t)rand();
        }
      }
    }
    size_t bytes = LCD_UPDATE_BYTES((size_t)lines);
    memcpy(original, update, sizeof update);
    static bool before[LCD_H][LCD_W], after[LCD_H][LCD_W];
    memset(before, 0, sizeof before);
    memset(after, 0, sizeof after);
    apply(before, original, bytes);
    frame_rotate(update, bytes);
    apply(after, update, bytes);
    for (int y = 0; y < 128; y++) {
      for (int x = 0; x < 128; x++) {
        CHECK(after[127 - y][127 - x] == before[y][x]);
      }
    }
    memcpy(update, original, sizeof update);
    frame_draw(update, bytes); /* this test is built for the board with the upside-down display */
    CHECK(sent_bytes == bytes);
    frame_rotate(sent, bytes);
    CHECK(memcmp(sent, original, bytes) == 0);
  }
  puts("all passed");
  return 0;
}
