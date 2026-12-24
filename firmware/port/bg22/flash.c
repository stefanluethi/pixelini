#include "flash.h"
#include "em_msc.h"
#include "flashplan.h"
#include <string.h>

_Static_assert(FLASH_PAGE_SIZE == 4 * FLASH_BLOCK, "8 KB pages");

void flash_start(void)
{
  MSC_Init();
}

void flash_stop(void)
{
  MSC_Deinit();
}

bool flash_write_block(uintptr_t address, const void *data, uint32_t len)
{
  uint32_t offset = address % FLASH_PAGE_SIZE;
  uint32_t *flash = (uint32_t *)address, *page = (uint32_t *)(address - offset);
  switch (flash_plan((const uint8_t *)page, FLASH_PAGE_SIZE, offset, data, len)) {
    case FLASH_KEEP:
      return true;
    case FLASH_REFUSE:
      return false;
    case FLASH_ERASE:
      if (MSC_ErasePage(page) != mscReturnOk) {
        return false;
      }
      break;
    case FLASH_PROGRAM:
      break;
  }
  return MSC_WriteWord(flash, data, len) == mscReturnOk && memcmp(flash, data, len) == 0;
}
