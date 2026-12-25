#include "serial.h"
#include "board.h"
#include "em_device.h"
#include "ticks.h"

/* STK3402 virtual COM port: PA0 TX, PA1 RX, PA5 connects it to the board controller */
#define PORT_A 0
#define PIN_TX 0
#define PIN_RX 1
#define PIN_ENABLE 5
#define BAUD 115200u

static volatile bool requested;
static bool sent; /* anything since serial_start() */

static void wake_enable(bool on)
{
  GPIO->IFC = 1u << PIN_RX;
  if (on) {
    GPIO->IEN |= 1u << PIN_RX;
  } else {
    GPIO->IEN &= ~(1u << PIN_RX);
  }
}

void serial_init(void)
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

void serial_on_gpio_irq(void)
{
  if (GPIO->IF & GPIO->IEN & (1u << PIN_RX)) {
    wake_enable(false);
    requested = true;
    ticks_wake = true;
  }
}

bool serial_requested(void)
{
  return requested;
}

void serial_rearm(void)
{
  requested = false;
  wake_enable(true);
}

void serial_start(void)
{
  sent = false;
  CMU->HFPERCLKEN0 |= CMU_HFPERCLKEN0_USART0;
  USART0->CTRL = USART_CTRL_OVS_X16;
  USART0->FRAME = USART_FRAME_DATABITS_EIGHT | USART_FRAME_PARITY_NONE | USART_FRAME_STOPBITS_ONE;
  USART0->CLKDIV = (uint32_t)(((uint64_t)256 * HFCLK_FAST_HZ + 8 * BAUD) / (16 * BAUD)) - 256;
  USART0->ROUTELOC0 = USART_ROUTELOC0_TXLOC_LOC0 | USART_ROUTELOC0_RXLOC_LOC0;
  USART0->ROUTEPEN = USART_ROUTEPEN_TXPEN | USART_ROUTEPEN_RXPEN;
  USART0->CMD = USART_CMD_CLEARRX | USART_CMD_CLEARTX | USART_CMD_RXEN | USART_CMD_TXEN;
}

void serial_stop(void)
{
  /* The flag is only set by a transmission. Without one, this would wait forever. */
  while (sent && !(USART0->STATUS & USART_STATUS_TXC)) {
  }
  USART0->CMD = USART_CMD_RXDIS | USART_CMD_TXDIS;
  USART0->ROUTEPEN = 0;
  CMU->HFPERCLKEN0 &= ~CMU_HFPERCLKEN0_USART0;
}

bool serial_receive(uint8_t *p, uint32_t n, uint32_t timeout)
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

void serial_send(const uint8_t *p, uint32_t n)
{
  sent = true;
  while (n--) {
    while (!(USART0->STATUS & USART_STATUS_TXBL)) {
    }
    USART0->TXDATA = *p++;
  }
}
