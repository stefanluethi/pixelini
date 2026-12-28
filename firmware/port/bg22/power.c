#include "power.h"
#include "board.h"
#include "em_chip.h"
#include "em_cmu.h"
#include "em_emu.h"
#include "em_wdog.h"
#include "watchdog.h"

#define RAM_USED_END 0x20006000u /* must match RAM in pixelini.ld */

static bool stay_awake;

/* Resets a chip that hangs for about 32 s. Its 1 kHz oscillator also runs in EM2. */
static void watchdog_start(void)
{
  CMU_ClockSelectSet(cmuClock_WDOG0CLK, cmuSelect_ULFRCO);
  CMU_ClockEnable(cmuClock_WDOG0, true);
  WDOG_Init_TypeDef wdog = WDOG_INIT_DEFAULT;
  wdog.em2Run = true;
  wdog.perSel = wdogPeriod_32k;
  WDOGn_Init(WDOG0, &wdog);
}

/* Errata WDOG_E301 and EMU_E303: an unfinished clear is lost in EM2, so wait for it. It takes a few
 * periods of 1 ms, therefore this isn't called at every wake-up. */
void watchdog_feed(void)
{
  WDOGn_Feed(WDOG0);
  WDOGn_SyncWait(WDOG0);
}

void power_init(void)
{
  CHIP_Init(); /* vendor workarounds for chip errata */

  /* Needed after every reset, see errata EMU_E302. */
  EMU_DCDCInit_TypeDef dcdc = EMU_DCDCINIT_DEFAULT;
  EMU_DCDCInit(&dcdc);

  CMU_HFRCODPLLBandSet(cmuHFRCODPLLFreq_4M0Hz);
  CMU_ClockSelectSet(cmuClock_SYSCLK, cmuSelect_HFRCODPLL);
  EMU_VScaleEM01(emuVScaleEM01_LowPower, true);

  EMU_EM23Init_TypeDef em23 = EMU_EM23INIT_DEFAULT;
  em23.vScaleEM23Voltage = emuVScaleEM23_LowPower;
  EMU_EM23Init(&em23);

  EMU_RamPowerDown(RAM_USED_END, 0);
  watchdog_start();
}

void power_fast(bool on)
{
  if (on) {
    EMU_VScaleEM01(emuVScaleEM01_HighPerformance, true);
    CMU_HFRCODPLLBandSet(cmuHFRCODPLLFreq_19M0Hz);
    EMU_VScaleEM01(emuVScaleEM01_HighPerformance, true); /* the line above may lower it again */
  } else {
    CMU_HFRCODPLLBandSet(cmuHFRCODPLLFreq_4M0Hz);
    EMU_VScaleEM01(emuVScaleEM01_LowPower, true);
  }
}

void power_stay_awake(bool on)
{
  stay_awake = on;
}

void power_sleep_em1(void)
{
  SCB->SCR &= ~SCB_SCR_SLEEPDEEP_Msk;
  __DSB();
  __WFI();
}

void power_sleep_em2(void)
{
  if (stay_awake) {
    power_sleep_em1();
  } else {
    EMU_EnterEM2(false); /* contains a workaround: the chip must fall asleep from code in RAM */
  }
}
