#include "flashplan.h"
#include <stdbool.h>
#include <string.h>

static bool erased(const uint8_t *p, uint32_t n)
{
  while (n--) {
    if (*p++ != 0xFF) {
      return false;
    }
  }
  return true;
}

flash_plan_t flash_plan(const uint8_t *page, uint32_t page_size, uint32_t offset, const uint8_t *data,
                        uint32_t len)
{
  bool same = memcmp(page + offset, data, len) == 0;
  if (offset == 0) {
    /* The same data can also be left over from an older clip, with more of it behind. */
    return same && erased(page + len, page_size - len) ? FLASH_KEEP : FLASH_ERASE;
  }
  return same ? FLASH_KEEP : erased(page + offset, len) ? FLASH_PROGRAM : FLASH_REFUSE;
}
