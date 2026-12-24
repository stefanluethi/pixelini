#include "loader.h"
#include "board.h"
#include "clip.h"
#include "crc.h"
#include "flash.h"
#include "frame.h"
#include "memlcd.h"
#include "power.h"
#include "serial.h"
#include "ticks.h"
#include <stdbool.h>
#include <stddef.h>
#include <string.h>

#define HELLO_TIMEOUT MS(400) /* noise on the line costs no more than this */
#define IDLE_TIMEOUT MS(3000)
#define BYTE_TIMEOUT MS(50)

#define BLOCK FLASH_BLOCK
#define PROTOCOL_VERSION 1
#define SEND_ROTATED 0x80000000u /* in the reply to a hello */

enum { ST_OK, ST_BAD_REQUEST, ST_FLASH_ERROR, ST_BAD_CLIP };

typedef struct {
  uint8_t start, type;
  uint16_t len;
  uint32_t arg;
  uint8_t data[BLOCK + 4]; /* payload, then CRC-32 of everything before it */
} packet_t;

/* The loading screen is drawn before the first block arrives, so both can share. */
static union {
  packet_t packet;
  uint8_t screen[LCD_UPDATE_BYTES(LCD_H)];
} buf __attribute__((aligned(4)));

/* Waits for a valid packet; anything else is skipped and the PC repeats it. */
static bool receive_packet(uint32_t timeout)
{
  packet_t *p = &buf.packet;
  uint32_t since = ticks_now();
  while (ticks_now() - since <= timeout) {
    if (!serial_receive(&p->start, 1, MS(5)) || p->start != 0xA5
        || !serial_receive(&p->type, 7, BYTE_TIMEOUT) || p->len > BLOCK
        || !serial_receive(p->data, p->len + 4u, BYTE_TIMEOUT)) {
      continue;
    }
    uint32_t crc;
    memcpy(&crc, p->data + p->len, 4);
    if (crc == crc32((const uint8_t *)p, 8u + p->len)) {
      return true;
    }
  }
  return false;
}

static void reply(uint8_t status, uint32_t value)
{
  struct {
    uint8_t start, type, status, version;
    uint32_t value, crc;
  } r = { 0x5A, buf.packet.type, status, PROTOCOL_VERSION, value, 0 };
  r.crc = crc32((const uint8_t *)&r, 8);
  serial_send((const uint8_t *)&r, sizeof r);
}

static uint8_t write_block(void)
{
  const packet_t *p = &buf.packet;
  if (p->arg % BLOCK || p->len == 0 || p->len % 4 || p->arg >= CLIP_MAX_BYTES) {
    return ST_BAD_REQUEST; /* never touches flash outside the clip area */
  }
  return flash_write_block(CLIP_ADDRESS + p->arg, p->data, p->len) ? ST_OK : ST_FLASH_ERROR;
}

/* Loading screen: an arrow into a progress bar of 100 x 8 pixels. */

#define BAR_X 14
#define BAR_Y 88
#define BAR_W 100
#define BAR_H 8

static uint8_t *draw_line(uint8_t *out, int y, int filled)
{
  *out++ = (uint8_t)(y + 1);
  for (int x = 0; x < LCD_W; x += 8) {
    uint8_t b = 0;
    for (int i = 0; i < 8; i++) {
      int px = x + i, dx = px < 64 ? 63 - px : px - 64;
      bool black = (y >= 28 && y < 50 && dx < 6) || (y >= 50 && y < 68 && dx < 68 - y);
      if (y >= BAR_Y - 3 && y < BAR_Y + BAR_H + 3 && px >= BAR_X - 3 && px < BAR_X + BAR_W + 3) {
        bool inside = y >= BAR_Y - 2 && y < BAR_Y + BAR_H + 2 && px >= BAR_X - 2 && px < BAR_X + BAR_W + 2;
        black = !inside || (y >= BAR_Y && y < BAR_Y + BAR_H && px >= BAR_X && px < BAR_X + filled);
      }
      b |= (uint8_t)(!black << i);
    }
    *out++ = b;
  }
  *out++ = 0;
  return out;
}

static void draw(uint8_t *out, int first, int lines, int filled)
{
  uint8_t *p = out;
  *p++ = LCD_CMD_WRITE;
  for (int y = first; y < first + lines; y++) {
    p = draw_line(p, y, filled);
  }
  *p = 0;
  frame_draw(out, LCD_UPDATE_BYTES(lines));
}

void loader_show_waiting(void)
{
  draw(buf.screen, 0, LCD_H, 0);
}

static load_result_t session(void)
{
  bool changed = false, started = false;
  uint32_t total = 1, done = 0;
  int filled = 0;

  while (receive_packet(started ? IDLE_TIMEOUT : HELLO_TIMEOUT)) {
    switch (buf.packet.type) {
      case 'H': /* arg: clip size */
        total = buf.packet.arg ? buf.packet.arg : 1;
        done = 0;
        filled = 0;
        if (!started) {
          started = true;
          loader_show_waiting();
          buf.packet.type = 'H';
        }
        reply(ST_OK, CLIP_MAX_BYTES | (BOARD_UPSIDE_DOWN ? SEND_ROTATED : 0));
        break;
      case 'D': { /* arg: offset */
        if (!started) {
          reply(ST_BAD_REQUEST, 0);
          break;
        }
        changed = true;
        uint8_t status = write_block();
        uint32_t offset = buf.packet.arg;
        if (status == ST_OK && offset + buf.packet.len > done) {
          done = offset + buf.packet.len;
          int now = done >= total ? BAR_W : (int)((uint64_t)done * BAR_W / total);
          if (now != filled) {
            static uint8_t bar[LCD_UPDATE_BYTES(BAR_H)] __attribute__((aligned(2)));
            filled = now;
            draw(bar, BAR_Y, BAR_H, filled);
          }
        }
        reply(status, offset);
        break;
      }
      case 'E': {
        bool valid = clip_open() != NULL;
        reply(valid ? ST_OK : ST_BAD_CLIP, 0);
        return changed && valid ? LOAD_DONE : started ? LOAD_CHANGED : LOAD_NOTHING;
      }
      default:
        reply(ST_BAD_REQUEST, 0);
    }
  }
  return started ? LOAD_CHANGED : LOAD_NOTHING;
}

load_result_t loader_run(void)
{
  power_fast(true);
  memlcd_set_clock(HFCLK_FAST_HZ);
  flash_start();
  serial_start();

  load_result_t result = session();

  serial_stop();
  flash_stop();
  memlcd_set_clock(HFCLK_HZ);
  power_fast(false);

  serial_rearm();
  return result;
}
