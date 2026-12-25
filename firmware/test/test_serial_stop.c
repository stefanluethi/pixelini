/* The real serial drivers, one build per board, with plain memory in place of the registers. serial_stop()
 * must wait for the last byte, but not for one that was never sent. */
#include "check.h"
#include "em_fake.h"
#include "serial.h"
#include "ticks.h"
#include "watchdog.h"
#include <signal.h>
#include <stdio.h>
#include <sys/time.h>
#include <unistd.h>

uart_t fake_uart;
gpio_t fake_gpio;
cmu_t fake_cmu;
volatile bool ticks_wake;
uint32_t ticks_now(void) { return 0; }
void watchdog_feed(void) {}

static volatile sig_atomic_t completed;

/* The last bit leaves the chip a little later. */
static void complete(int signal)
{
  (void)signal;
  completed = 1;
  fake_uart.STATUS |= UART_TXC;
}

int main(void)
{
  alarm(5); /* ends the test if a driver waits forever */

  /* Woken by noise: started, nothing received, nothing sent. */
  for (int i = 0; i < 2; i++) {
    fake_uart.STATUS = UART_RESET_STATUS;
    serial_start();
    serial_stop();
  }

  fake_uart.STATUS = UART_RESET_STATUS;
  serial_start();
  serial_send((const uint8_t *)"Z", 1);
  CHECK(fake_uart.TXDATA == 'Z');
  signal(SIGVTALRM, complete);
  struct itimerval soon = { .it_value.tv_usec = 20000 };
  CHECK(setitimer(ITIMER_VIRTUAL, &soon, NULL) == 0);
  serial_stop();
  CHECK(completed);

  /* The next time nothing is sent again. */
  fake_uart.STATUS = UART_RESET_STATUS;
  serial_start();
  serial_stop();
  puts("ok");
}
