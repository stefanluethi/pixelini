#include "input.h"
#include "board.h"
#include "em_acmp.h"
#include "em_device.h"
#include "power.h"
#include "serial.h"
#include "ticks.h"

/* BTN0 is PF6, BTN1 PF7, and the pads of the slider PC0 to PC3. */
#define PORT_F 5
#define PIN_BTN0 6
#define PIN_BTN1 7
#define DEBOUNCE_TICKS 655u     /* 20 ms */
#define LONG_PRESS_TICKS 49152u /* 1.5 s */

static volatile uint32_t presses;
static volatile bool long_press;
static uint32_t last_edge[2];

static bool is_down(unsigned i)
{
  return !(GPIO->P[PORT_F].DIN & (1u << (PIN_BTN0 + i)));
}

/* Runs 1.5 s after BTN0 went down, unless it was released before. */
static void on_alarm(void)
{
  if (is_down(0)) {
    long_press = true;
    ticks_wake = true;
  }
}

static void on_edge(void)
{
  uint32_t flags = GPIO->IF & ((1u << PIN_BTN0) | (1u << PIN_BTN1));
  GPIO->IFC = flags;
  uint32_t now = ticks_now();
  for (unsigned i = 0; i < 2; i++) {
    if (!(flags & (1u << (PIN_BTN0 + i)))) {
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

void GPIO_EVEN_IRQHandler(void)
{
  on_edge();
}

void GPIO_ODD_IRQHandler(void)
{
  serial_on_gpio_irq();
  on_edge();
}

void input_init(void)
{
  CMU->HFBUSCLKEN0 |= CMU_HFBUSCLKEN0_GPIO;
  GPIO->P[PORT_F].MODEL = (GPIO->P[PORT_F].MODEL & ~(0xFFu << (PIN_BTN0 * 4)))
                          | (_GPIO_P_MODEL_MODE0_INPUT << (PIN_BTN0 * 4))
                          | (_GPIO_P_MODEL_MODE0_INPUT << (PIN_BTN1 * 4));
  /* External interrupts 6 and 7, from port F pins 6 and 7, on both edges. */
  GPIO->EXTIPSELL = (GPIO->EXTIPSELL & ~(0xFFu << (PIN_BTN0 * 4)))
                    | (5u << (PIN_BTN0 * 4)) | (5u << (PIN_BTN1 * 4));
  GPIO->EXTIPINSELL = (GPIO->EXTIPINSELL & ~(0xFFu << (PIN_BTN0 * 4)))
                      | (2u << (PIN_BTN0 * 4)) | (3u << (PIN_BTN1 * 4));
  const uint32_t both = (1u << PIN_BTN0) | (1u << PIN_BTN1);
  GPIO->EXTIRISE |= both;
  GPIO->EXTIFALL |= both;
  GPIO->IFC = both;
  GPIO->IEN |= both;
  last_edge[0] = last_edge[1] = ticks_now() - DEBOUNCE_TICKS - 1;
  NVIC_EnableIRQ(GPIO_EVEN_IRQn);
  NVIC_EnableIRQ(GPIO_ODD_IRQn);
}

uint32_t input_take_presses(void)
{
  __disable_irq();
  uint32_t p = presses;
  presses = 0;
  __enable_irq();
  return p;
}

uint32_t input_down(void)
{
  return (is_down(0) ? BUTTON_0 : 0u) | (is_down(1) ? BUTTON_1 : 0u);
}

bool input_take_long_press(void)
{
  __disable_irq();
  bool l = long_press;
  long_press = false;
  __enable_irq();
  return l;
}

/* Touch slider. ACMP0 oscillates with the pad's capacitance; TIMER1 counts the
 * oscillations for a fixed time set by TIMER0. A finger makes it slower. */

#define PADS 4
#define SENSE_US 700u

static const ACMP_Channel_TypeDef pads[PADS] = {
  acmpInputAPORT1XCH0, acmpInputAPORT2XCH1, acmpInputAPORT1XCH2, acmpInputAPORT2XCH3,
};
uint16_t slider_count[PADS], slider_idle[PADS]; /* not static: read by the debugger */
static volatile bool sensed;

void TIMER0_IRQHandler(void)
{
  TIMER1->CMD = TIMER_CMD_STOP;
  TIMER0->IFC = TIMER_IFC_OF;
  sensed = true;
}

static void measure(void)
{
  ACMP_Enable(ACMP0);
  for (unsigned i = 0; i < PADS; i++) {
    ACMP_CapsenseChannelSet(ACMP0, pads[i]);
    TIMER0->CNT = 0;
    TIMER1->CNT = 0;
    sensed = false;
    TIMER1->CMD = TIMER_CMD_START;
    TIMER0->CMD = TIMER_CMD_START;
    __disable_irq();
    while (!sensed) {
      power_sleep_em1();
      __enable_irq();
      __ISB();
      __disable_irq();
    }
    __enable_irq();
    slider_count[i] = (uint16_t)TIMER1->CNT;
  }
  ACMP_Disable(ACMP0);
}

void move_start(void)
{
  CMU->HFPERCLKEN0 |= CMU_HFPERCLKEN0_TIMER0 | CMU_HFPERCLKEN0_TIMER1 | CMU_HFPERCLKEN0_ACMP0;
  CMU->HFBUSCLKEN0 |= CMU_HFBUSCLKEN0_PRS;

  TIMER0->CTRL = TIMER_CTRL_MODE_UP | TIMER_CTRL_OSMEN;
  TIMER0->TOP = HFCLK_HZ / 1000000u * SENSE_US;
  TIMER0->IFC = TIMER_IFC_OF;
  TIMER0->IEN = TIMER_IEN_OF;
  NVIC_EnableIRQ(TIMER0_IRQn);

  TIMER1->CTRL = TIMER_CTRL_CLKSEL_CC1;
  TIMER1->TOP = 0xFFFF;
  TIMER1->CC[1].CTRL = TIMER_CC_CTRL_MODE_INPUTCAPTURE | TIMER_CC_CTRL_PRSSEL_PRSCH0
                       | TIMER_CC_CTRL_INSEL_PRS | TIMER_CC_CTRL_ICEVCTRL_RISING
                       | TIMER_CC_CTRL_ICEDGE_BOTH;
  PRS->CH[0].CTRL = PRS_CH_CTRL_SOURCESEL_ACMP0 | PRS_CH_CTRL_SIGSEL_ACMP0OUT;

  ACMP_CapsenseInit_TypeDef init = ACMP_CAPSENSE_INIT_DEFAULT;
  ACMP_CapsenseInit(ACMP0, &init);

  measure(); /* the first round settles the comparator */
  measure();
  for (unsigned i = 0; i < PADS; i++) {
    slider_idle[i] = slider_count[i];
  }
}

void move_stop(void)
{
  ACMP_Disable(ACMP0);
  NVIC_DisableIRQ(TIMER0_IRQn);
  CMU->HFPERCLKEN0 &= ~(CMU_HFPERCLKEN0_TIMER0 | CMU_HFPERCLKEN0_TIMER1 | CMU_HFPERCLKEN0_ACMP0);
  CMU->HFBUSCLKEN0 &= ~CMU_HFBUSCLKEN0_PRS;
}

int move_read(void)
{
  measure();
  int half[2] = { 0, 0 };
  for (unsigned i = 0; i < PADS; i++) {
    int idle = slider_idle[i], drop = idle - slider_count[i];
    if (drop <= 0) {
      slider_idle[i] = slider_count[i]; /* learn the untouched level at once ... */
    } else if (drop < idle / 16) {
      slider_idle[i]--; /* ... and follow slow drift downwards */
    } else if (drop > idle / 8) {
      half[i / 2] += drop * 256 / idle;
    }
  }
  return half[0] == half[1] ? 0 : half[0] > half[1] ? -1 : 1;
}
