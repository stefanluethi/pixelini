#include "flash.h"
#include "em_msc.h"
#include <string.h>

void flash_start(void)
{
  MSC_Init();
}

void flash_stop(void)
{
  MSC_Deinit();
}

/* A block is exactly one flash page. */
_Static_assert(FLASH_PAGE_SIZE == FLASH_BLOCK, "one page per block");

bool flash_write_block(uintptr_t address, const void *data, uint32_t len)
{
  uint32_t *flash = (uint32_t *)address;
  return MSC_ErasePage(flash) == mscReturnOk && MSC_WriteWord(flash, data, len) == mscReturnOk
         && memcmp(flash, data, len) == 0;
}
