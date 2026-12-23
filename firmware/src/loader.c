#include "loader.h"
#include "clip.h"
#include "em_device.h"
#include "em_msc.h"
#include "memlcd.h"
#include "power.h"
#include "ticks.h"
#include <string.h>

/* STK3402 virtual COM port: PA0 TX, PA1 RX, PA5 connects it to the board controller */
#define PORT_A 0
#define PIN_TX 0
#define PIN_RX 1
#define PIN_ENABLE 5
#define BAUD 115200u

#define MS(ms) ((uint32_t)(ms) * 32768u / 1000u)
#define HELLO_TIMEOUT MS(400) /* noise on the line costs no more than this */
#define IDLE_TIMEOUT MS(3000)
#define BYTE_TIMEOUT MS(50)

#define BLOCK FLASH_PAGE_SIZE
#define PROTOCOL_VERSION 1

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

static volatile bool requested;

static void wake_enable(bool on)
{
  GPIO->IFC = 1u << PIN_RX;
  if (on) {
    GPIO->IEN |= 1u << PIN_RX;
  } else {
    GPIO->IEN &= ~(1u << PIN_RX);
  }
}

void loader_init(void)
{
  CMU->HFBUSCLKEN0 |= CMU_HFBUSCLKEN0_GPIO;
  GPIO->P[PORT_A].DOUT |= (1u << PIN_TX) | (1u << PIN_RX) | (1u << PIN_ENABLE);
  GPIO->P[PORT_A].MODEL = (GPIO->P[PORT_A].MODEL & ~0x00F000FFu)
                          | (_GPIO_P_MODEL_MODE0_PUSHPULL << (PIN_TX * 4))
                          | (_GPIO_P_MODEL_MODE0_INPUTPULL << (PIN_RX * 4)) /* up, as DOUT is 1 */
                          | (_GPIO_P_MODEL_MODE0_PUSHPULL << (PIN_ENABLE * 4));
  /* External interrupt 1 from PA1, falling edge: the start bit. */
  GPIO->EXTIPSELL &= ~(0xFu << (PIN_RX * 4));
  GPIO->EXTIPINSELL = (GPIO->EXTIPINSELL & ~(0xFu << (PIN_RX * 4))) | (1u << (PIN_RX * 4));
  GPIO->EXTIFALL |= 1u << PIN_RX;
  wake_enable(true);
  NVIC_EnableIRQ(GPIO_ODD_IRQn);
}

void loader_on_gpio_irq(void)
{
  if (GPIO->IF & GPIO->IEN & (1u << PIN_RX)) {
    wake_enable(false);
    requested = true;
    ticks_wake = true;
  }
}

bool loader_requested(void)
{
  return requested;
}

static void uart_start(void)
{
  CMU->HFPERCLKEN0 |= CMU_HFPERCLKEN0_USART0;
  USART0->CTRL = USART_CTRL_OVS_X16;
  USART0->FRAME = USART_FRAME_DATABITS_EIGHT | USART_FRAME_PARITY_NONE | USART_FRAME_STOPBITS_ONE;
  USART0->CLKDIV = (uint32_t)(((uint64_t)256 * HFCLK_FAST_HZ + 8 * BAUD) / (16 * BAUD)) - 256;
  USART0->ROUTELOC0 = USART_ROUTELOC0_TXLOC_LOC0 | USART_ROUTELOC0_RXLOC_LOC0;
  USART0->ROUTEPEN = USART_ROUTEPEN_TXPEN | USART_ROUTEPEN_RXPEN;
  USART0->CMD = USART_CMD_CLEARRX | USART_CMD_CLEARTX | USART_CMD_RXEN | USART_CMD_TXEN;
}

static void uart_stop(void)
{
  while (!(USART0->STATUS & USART_STATUS_TXC)) {
  }
  USART0->CMD = USART_CMD_RXDIS | USART_CMD_TXDIS;
  USART0->ROUTEPEN = 0;
  CMU->HFPERCLKEN0 &= ~CMU_HFPERCLKEN0_USART0;
}

static bool receive(uint8_t *p, uint32_t n, uint32_t timeout)
{
  uint32_t since = ticks_now();
  while (n) {
    if (USART0->STATUS & USART_STATUS_RXDATAV) {
      *p++ = (uint8_t)USART0->RXDATA;
      n--;
      since = ticks_now();
    } else if (ticks_now() - since > timeout) {
      return false;
    }
  }
  return true;
}

/* Waits for a valid packet; anything else is skipped and the PC repeats it. */
static bool receive_packet(uint32_t timeout)
{
  packet_t *p = &buf.packet;
  uint32_t since = ticks_now();
  while (ticks_now() - since <= timeout) {
    if (!receive(&p->start, 1, MS(5)) || p->start != 0xA5
        || !receive(&p->type, 7, BYTE_TIMEOUT) || p->len > BLOCK
        || !receive(p->data, p->len + 4u, BYTE_TIMEOUT)) {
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
  for (unsigned i = 0; i < sizeof r; i++) {
    while (!(USART0->STATUS & USART_STATUS_TXBL)) {
    }
    USART0->TXDATA = ((const uint8_t *)&r)[i];
  }
}

static uint8_t write_block(void)
{
  const packet_t *p = &buf.packet;
  if (p->arg % BLOCK || p->len == 0 || p->len % 4 || p->arg >= CLIP_MAX_BYTES) {
    return ST_BAD_REQUEST; /* never touches flash outside the clip area */
  }
  uint32_t *flash = (uint32_t *)(CLIP_ADDRESS + p->arg);
  if (MSC_ErasePage(flash) != mscReturnOk
      || MSC_WriteWord(flash, p->data, p->len) != mscReturnOk
      || memcmp(flash, p->data, p->len) != 0) {
    return ST_FLASH_ERROR;
  }
  return ST_OK;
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
  memlcd_send(out, LCD_UPDATE_BYTES(lines));
}

static bool session(void)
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
          draw(buf.screen, 0, LCD_H, 0);
          buf.packet.type = 'H';
        }
        reply(ST_OK, CLIP_MAX_BYTES);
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
      case 'E':
        reply(clip_open() ? ST_OK : ST_BAD_CLIP, 0);
        return changed || started;
      default:
        reply(ST_BAD_REQUEST, 0);
    }
  }
  return changed || started;
}

bool loader_run(void)
{
  power_fast(true);
  memlcd_set_clock(HFCLK_FAST_HZ);
  MSC_Init();
  uart_start();

  bool changed = session();

  uart_stop();
  MSC_Deinit();
  memlcd_set_clock(HFCLK_HZ);
  power_fast(false);

  requested = false;
  wake_enable(true);
  return changed;
}
