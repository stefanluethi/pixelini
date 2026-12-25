#include "ticks.h"
#include "em_device.h"
#include "power.h"

#define LFXO_TUNING 21 /* STK3402 crystal, from the vendor's board configuration */

volatile bool ticks_wake;
static volatile bool expired;
static void (*alarm_handler)(void);

void ticks_init(void)
{
  CMU->HFBUSCLKEN0 |= CMU_HFBUSCLKEN0_LE;
  CMU->LFXOCTRL = (CMU->LFXOCTRL & ~_CMU_LFXOCTRL_TUNING_MASK)
                  | (LFXO_TUNING << _CMU_LFXOCTRL_TUNING_SHIFT);
  CMU->OSCENCMD = CMU_OSCENCMD_LFXOEN;
  while (!(CMU->STATUS & CMU_STATUS_LFXORDY)) {
  }
  CMU->LFECLKSEL = CMU_LFECLKSEL_LFE_LFXO;
  CMU->LFECLKEN0 |= CMU_LFECLKEN0_RTCC;
  while (CMU->SYNCBUSY & CMU_SYNCBUSY_LFECLKEN0) {
  }
  RTCC->CC[1].CTRL = RTCC_CC_CTRL_MODE_OUTPUTCOMPARE | RTCC_CC_CTRL_COMPBASE_CNT;
  RTCC->CC[2].CTRL = RTCC_CC_CTRL_MODE_OUTPUTCOMPARE | RTCC_CC_CTRL_COMPBASE_CNT;
  RTCC->CTRL = RTCC_CTRL_CNTPRESC_DIV1 | RTCC_CTRL_CNTTICK_PRESC | RTCC_CTRL_ENABLE;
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
  RTCC->IFC = flags;
  RTCC->IEN &= ~flags; /* every compare is used once */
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
  RTCC->CC[2].CCV = when;
  RTCC->IFC = RTCC_IFC_CC2;
  RTCC->IEN |= RTCC_IEN_CC2;
  __enable_irq();
}

void ticks_alarm_cancel(void)
{
  __disable_irq();
  RTCC->IEN &= ~RTCC_IEN_CC2;
  __enable_irq();
}

bool ticks_sleep_until(uint32_t when)
{
  __disable_irq();
  expired = false;
  RTCC->CC[1].CCV = when;
  RTCC->IFC = RTCC_IFC_CC1;
  /* A compare value this close could be missed, so wait for it awake. */
  if ((int32_t)(when - ticks_now()) < 3) {
    while ((int32_t)(when - ticks_now()) > 0) {
    }
    expired = true;
  } else {
    RTCC->IEN |= RTCC_IEN_CC1;
  }
  while (!expired && !ticks_wake) {
    power_sleep_em2();
    __enable_irq(); /* let the pending handler run */
    __ISB();
    __disable_irq();
  }
  RTCC->IEN &= ~RTCC_IEN_CC1;
  bool woken = ticks_wake;
  ticks_wake = false;
  __enable_irq();
  return !woken;
}
