#include "input.h"
#include "board.h"
#include "em_cmu.h"
#include "em_gpio.h"
#include "motion.h"
#include "serial.h"
#include "ticks.h"

/* Button 0 is A, button 1 is B; both connect to ground. */
#define DEBOUNCE_TICKS MS(20)
#define LONG_PRESS_TICKS MS(1500)

static const uint8_t pins[2] = { BUTTON_A, BUTTON_B };
static volatile uint32_t presses;
static volatile bool long_press;
static uint32_t last_edge[2];

static bool is_down(unsigned i)
{
  return !GPIO_PinInGet(BUTTON_PORT, pins[i]);
}

/* Runs 1.5 s after button A went down, unless it was released before. */
static void on_alarm(void)
{
  if (is_down(0)) {
    long_press = true;
    ticks_wake = true;
  }
}

static void on_edge(uint32_t flags)
{
  uint32_t now = ticks_now();
  for (unsigned i = 0; i < 2; i++) {
    if (!(flags & (1u << pins[i]))) {
      continue;
    }
    bool settled = now - last_edge[i] > DEBOUNCE_TICKS;
    last_edge[i] = now;
    if (is_down(i)) {
      if (settled) {
        presses |= 1u << i;
        ticks_wake = true;
      }
      if (i == 0) {
        ticks_alarm(now + LONG_PRESS_TICKS, on_alarm);
      }
    } else if (i == 0) {
      ticks_alarm_cancel();
    }
  }
}

static void on_gpio(void)
{
  serial_on_gpio_irq(); /* clears its own flag */
  uint32_t flags = GPIO_IntGetEnabled() & ((1u << BUTTON_A) | (1u << BUTTON_B) | (1u << MOTION_INT1));
  GPIO_IntClear(flags);
  if (flags & (1u << MOTION_INT1)) {
    ticks_wake = true;
  }
  on_edge(flags);
}

void GPIO_EVEN_IRQHandler(void)
{
  on_gpio();
}

void GPIO_ODD_IRQHandler(void)
{
  on_gpio();
}

void input_init(void)
{
  CMU_ClockEnable(cmuClock_GPIO, true);
  last_edge[0] = last_edge[1] = ticks_now() - DEBOUNCE_TICKS - 1;
  for (unsigned i = 0; i < 2; i++) {
    GPIO_PinModeSet(BUTTON_PORT, pins[i], gpioModeInputPullFilter, 1);
  }
  /* Let the pull-ups charge the lines before the first look. */
  for (uint32_t until = ticks_now() + 33; (int32_t)(until - ticks_now()) > 0;) {
  }
  for (unsigned i = 0; i < 2; i++) {
    GPIO_ExtIntConfig(BUTTON_PORT, pins[i], pins[i], true, true, true);
  }
  GPIO_ExtIntConfig(MOTION_PORT, MOTION_INT1, MOTION_INT1, true, false, false);
  NVIC_EnableIRQ(GPIO_EVEN_IRQn);
  NVIC_EnableIRQ(GPIO_ODD_IRQn);
}

uint32_t input_down(void)
{
  return (is_down(0) ? BUTTON_0 : 0u) | (is_down(1) ? BUTTON_1 : 0u);
}

uint32_t input_take_presses(void)
{
  __disable_irq();
  uint32_t p = presses;
  presses = 0;
  __enable_irq();
  return p;
}

bool input_take_long_press(void)
{
  __disable_irq();
  bool l = long_press;
  long_press = false;
  __enable_irq();
  return l;
}

bool motion_pin_high(void)
{
  return GPIO_PinInGet(MOTION_PORT, MOTION_INT1);
}

void motion_pin_wake(bool on)
{
  if (on) {
    GPIO_PinModeSet(MOTION_PORT, MOTION_INT1, gpioModeInput, 0);
    GPIO_IntClear(1u << MOTION_INT1);
    GPIO_IntEnable(1u << MOTION_INT1);
    if (motion_pin_high()) {
      ticks_wake = true; /* the edge came before the interrupt was enabled */
    }
  } else {
    /* Also off, as the pin floats if there is no sensor. */
    GPIO_IntDisable(1u << MOTION_INT1);
    GPIO_PinModeSet(MOTION_PORT, MOTION_INT1, gpioModeDisabled, 0);
  }
}

/* Moving is done by tilting. */

void move_start(void)
{
  motion_tilt_start();
}

void move_stop(void)
{
}

int move_read(void)
{
  return motion_tilt();
}
