#include "power.h"
#include "em_chip.h"
#include "em_cmu.h"
#include "em_emu.h"

#define RAM_USED_END 0x20004000u /* must match RAM in pixelini.ld */

void power_init(void)
{
  CHIP_Init(); /* vendor workarounds for chip errata */

  /* The converter's low-power mode is enough at our few mA, also while running. */
  EMU_DCDCInit_TypeDef dcdc = EMU_DCDCINIT_DEFAULT;
  dcdc.dcdcMode = emuDcdcMode_LowPower;
  EMU_DCDCInit(&dcdc);

  CMU_HFRCOBandSet(cmuHFRCOFreq_4M0Hz);
  EMU_VScaleEM01(emuVScaleEM01_LowPower, true);

  EMU_EM23Init_TypeDef em23 = EMU_EM23INIT_DEFAULT;
  em23.vScaleEM23Voltage = emuVScaleEM23_LowPower;
  EMU_EM23Init(&em23);

  EMU_RamPowerDown(RAM_USED_END, 0);
}

void power_fast(bool on)
{
  if (on) {
    EMU_VScaleEM01(emuVScaleEM01_HighPerformance, true);
    CMU_HFRCOBandSet(cmuHFRCOFreq_19M0Hz);
  } else {
    CMU_HFRCOBandSet(cmuHFRCOFreq_4M0Hz);
    EMU_VScaleEM01(emuVScaleEM01_LowPower, true);
  }
}

void power_sleep_em1(void)
{
  SCB->SCR &= ~SCB_SCR_SLEEPDEEP_Msk;
  __DSB();
  __WFI();
}

void power_sleep_em2(void)
{
  SCB->SCR |= SCB_SCR_SLEEPDEEP_Msk;
  __DSB();
  __WFI();
}
