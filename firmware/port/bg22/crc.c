#include "crc.h"
#include "em_cmu.h"
#include "em_gpcrc.h"

uint32_t crc32(const uint8_t *p, uint32_t n)
{
  CMU_ClockEnable(cmuClock_GPCRC, true);
  GPCRC_Init_TypeDef init = GPCRC_INIT_DEFAULT; /* the zlib polynomial */
  init.initValue = 0xFFFFFFFFu;
  GPCRC_Init(GPCRC, &init);
  GPCRC_Start(GPCRC);
  for (; n >= 4; n -= 4, p += 4) {
    GPCRC_InputU32(GPCRC, *(const uint32_t *)(const void *)p);
  }
  while (n--) {
    GPCRC_InputU8(GPCRC, *p++);
  }
  uint32_t crc = ~GPCRC_DataRead(GPCRC);
  GPCRC_Enable(GPCRC, false);
  CMU_ClockEnable(cmuClock_GPCRC, false);
  return crc;
}
