#include "crc.h"
#include "em_device.h"

/* Uses the GPCRC peripheral. */
uint32_t crc32(const uint8_t *p, uint32_t n)
{
  CMU->HFBUSCLKEN0 |= CMU_HFBUSCLKEN0_GPCRC;
  GPCRC->CTRL = GPCRC_CTRL_POLYSEL_CRC32 | GPCRC_CTRL_EN;
  GPCRC->INIT = 0xFFFFFFFFu;
  GPCRC->CMD = GPCRC_CMD_INIT;
  for (; n >= 4; n -= 4, p += 4) {
    GPCRC->INPUTDATA = *(const uint32_t *)(const void *)p;
  }
  while (n--) {
    GPCRC->INPUTDATABYTE = *p++;
  }
  uint32_t crc = ~GPCRC->DATA;
  GPCRC->CTRL = 0;
  CMU->HFBUSCLKEN0 &= ~CMU_HFBUSCLKEN0_GPCRC;
  return crc;
}
