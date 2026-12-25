#include "ticks.h"
#include "em_cmu.h"
#include "em_rtcc.h"
#include "power.h"
#include "watchdog.h"

/* 7 pF crystal: 2 x 7 pF less about 2 pF of the board and 4 pF fixed, in steps of 0.26 pF. */
#define LFXO_TUNING 31
#define LFXO_GAIN 1 /* for 6 to 10 pF */

#define FEED_EVERY MS(8000)

volatile bool ticks_wake;
static volatile bool expired;
static void (*alarm_handler)(void);
static uint32_t last_feed;

/* Without its crystal the device would be dead, so then the less accurate RC oscillator has to do. */
static CMU_Select_TypeDef start_oscillator(void)
{
  CMU_LFXOInit_TypeDef lfxo = CMU_LFXOINIT_DEFAULT;
  lfxo.gain = LFXO_GAIN;
  lfxo.capTune = LFXO_TUNING;
  lfxo.forceEn = true;
  CMU_LFXOInit(&lfxo);
  /* It takes about 0.2 s. A round is 5 cycles or more at 4 MHz: this waits for at least 1.2 s. */
  for (uint32_t n = 1000000; n; n--) {
    if (LFXO->STATUS & LFXO_STATUS_RDY) {
      return cmuSelect_LFXO;
    }
  }
  LFXO->CTRL_CLR = LFXO_CTRL_FORCEEN;
  CMU_ClockEnable(cmuClock_LFRCO, true);
  return cmuSelect_LFRCO;
}

void ticks_init(void)
{
  CMU_Select_TypeDef source = start_oscillator();
  CMU_ClockSelectSet(cmuClock_RTCCCLK, source);
  CMU_ClockSelectSet(cmuClock_EM23GRPACLK, source); /* LETIMER0, for the display */
  CMU_ClockEnable(cmuClock_RTCC, true);

  RTCC_Init_TypeDef rtcc = RTCC_INIT_DEFAULT;
  rtcc.presc = rtccCntPresc_1;
  RTCC_Init(&rtcc);
  while (RTCC->SYNCBUSY) {
  }
  RTCC_CCChConf_TypeDef compare = RTCC_CH_INIT_COMPARE_DEFAULT;
  RTCC_ChannelInit(1, &compare);
  RTCC_ChannelInit(2, &compare);
  NVIC_ClearPendingIRQ(RTCC_IRQn);
  NVIC_EnableIRQ(RTCC_IRQn);
}

uint32_t ticks_now(void)
{
  return RTCC->CNT;
}

void RTCC_IRQHandler(void)
{
  uint32_t flags = RTCC->IF & RTCC->IEN;
  RTCC->IF_CLR = flags;
  RTCC->IEN_CLR = flags; /* every compare is used once */
  if (flags & RTCC_IF_CC1) {
    expired = true;
  }
  if (flags & RTCC_IF_CC2) {
    alarm_handler();
  }
}

void ticks_alarm(uint32_t when, void (*handler)(void))
{
  __disable_irq();
  alarm_handler = handler;
  RTCC->CC[2].OCVALUE = when;
  RTCC->IF_CLR = RTCC_IF_CC2;
  RTCC->IEN_SET = RTCC_IEN_CC2;
  __enable_irq();
}

void ticks_alarm_cancel(void)
{
  __disable_irq();
  RTCC->IEN_CLR = RTCC_IEN_CC2;
  __enable_irq();
}

/* Long sleeps end early, so that the watchdog gets fed. */
bool ticks_sleep_until(uint32_t when)
{
  uint32_t now = ticks_now();
  if (now - last_feed >= FEED_EVERY) {
    watchdog_feed();
    last_feed = now;
  }
  uint32_t until = (int32_t)(when - now) > (int32_t)FEED_EVERY ? now + FEED_EVERY : when;

  __disable_irq();
  expired = false;
  RTCC->CC[1].OCVALUE = until;
  RTCC->IF_CLR = RTCC_IF_CC1;
  /* A compare value this close could be missed, so wait for it awake. */
  if ((int32_t)(until - ticks_now()) < 3) {
    while ((int32_t)(until - ticks_now()) > 0) {
    }
    expired = true;
  } else {
    RTCC->IEN_SET = RTCC_IEN_CC1;
  }
  while (!expired && !ticks_wake) {
    power_sleep_em2();
    __enable_irq(); /* let the pending handler run */
    __ISB();
    __disable_irq();
  }
  RTCC->IEN_CLR = RTCC_IEN_CC1;
  bool woken = ticks_wake;
  ticks_wake = false;
  __enable_irq();
  return !woken && until == when;
}
