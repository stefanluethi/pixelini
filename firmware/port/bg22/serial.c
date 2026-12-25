#include "serial.h"
#include "board.h"
#include "em_cmu.h"
#include "em_eusart.h"
#include "em_gpio.h"
#include "ticks.h"
#include "watchdog.h"
#include <stddef.h>

static volatile bool requested;
static bool sent; /* anything since serial_start() */

static void wake_enable(bool on)
{
  GPIO_IntClear(1u << SERIAL_RX);
  if (on) {
    GPIO_IntEnable(1u << SERIAL_RX);
  } else {
    GPIO_IntDisable(1u << SERIAL_RX);
  }
}

void serial_init(void)
{
  CMU_ClockEnable(cmuClock_GPIO, true);
  /* Nothing is connected most of the time, so RX needs its pull-up. TX idles high through one too, and
   * is only driven during a transfer: it must not feed a dock that has no power. */
  GPIO_PinModeSet(SERIAL_PORT, SERIAL_RX, gpioModeInputPull, 1);
  GPIO_PinModeSet(SERIAL_PORT, SERIAL_TX, gpioModeInputPull, 1);
  GPIO_ExtIntConfig(SERIAL_PORT, SERIAL_RX, SERIAL_RX, false, true, false); /* the start bit */
  wake_enable(true);
  NVIC_EnableIRQ(GPIO_EVEN_IRQn);
}

void serial_on_gpio_irq(void)
{
  if (GPIO_IntGetEnabled() & (1u << SERIAL_RX)) {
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
  watchdog_feed();
  CMU_ClockSelectSet(cmuClock_EUART0CLK, cmuSelect_EM01GRPACLK);
  CMU_ClockEnable(cmuClock_EUART0, true);
  GPIO_PinModeSet(SERIAL_PORT, SERIAL_TX, gpioModePushPull, 1);
  GPIO->EUARTROUTE[0].RXROUTE = (SERIAL_PORT << _GPIO_EUART_RXROUTE_PORT_SHIFT)
                                | (SERIAL_RX << _GPIO_EUART_RXROUTE_PIN_SHIFT);
  GPIO->EUARTROUTE[0].TXROUTE = (SERIAL_PORT << _GPIO_EUART_TXROUTE_PORT_SHIFT)
                                | (SERIAL_TX << _GPIO_EUART_TXROUTE_PIN_SHIFT);
  EUSART_UartInit_TypeDef init = EUSART_UART_INIT_DEFAULT_HF;
  init.baudrate = SERIAL_BAUD;
  EUSART_UartInitHf(EUART0, &init);
  GPIO->EUARTROUTE[0].ROUTEEN = GPIO_EUART_ROUTEEN_TXPEN;
}

void serial_stop(void)
{
  /* The flag is only set by a transmission. Without one, this would wait forever. */
  while (sent && !(EUART0->STATUS & EUSART_STATUS_TXC)) {
  }
  EUSART_Enable(EUART0, eusartDisable);
  GPIO->EUARTROUTE[0].ROUTEEN = 0;
  CMU_ClockEnable(cmuClock_EUART0, false);
  GPIO_PinModeSet(SERIAL_PORT, SERIAL_TX, gpioModeInputPull, 1);
}

bool serial_receive(uint8_t *p, uint32_t n, uint32_t timeout)
{
  uint32_t since = ticks_now();
  while (n) {
    if (EUART0->STATUS & EUSART_STATUS_RXFL) {
      *p++ = (uint8_t)EUART0->RXDATA;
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
  watchdog_feed(); /* once per block; the PC is waiting for the answer and sends nothing */
  while (n--) {
    EUSART_Tx(EUART0, *p++);
  }
}
