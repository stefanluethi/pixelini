/* The parts of the chip that need no simulated time: CRC unit and flash. */
#include "board.h"
#include "../check.h"
#include "crc.h"
#include "flash.h"
#include "flashplan.h"
#include <string.h>

uint8_t sim_clip[CLIP_MAX_BYTES] __attribute__((aligned(8192)));

uint32_t crc32(const uint8_t *p, uint32_t n)
{
  uint32_t crc = 0xFFFFFFFFu;
  while (n--) {
    crc ^= *p++;
    for (int i = 0; i < 8; i++) {
      crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
    }
  }
  return ~crc;
}

void flash_start(void) {}
void flash_stop(void) {}

#define PAGE (SIM_WEARABLE ? 8192u : 2048u)

bool flash_write_block(uintptr_t address, const void *data, uint32_t len)
{
  uint32_t at = (uint32_t)(address - CLIP_ADDRESS), offset = at % PAGE;
  CHECK(at + len <= CLIP_MAX_BYTES && len % 4 == 0);
  if (SIM_WEARABLE) {
    switch (flash_plan(sim_clip + at - offset, PAGE, offset, data, len)) {
      case FLASH_KEEP:
        return true;
      case FLASH_REFUSE:
        return false;
      case FLASH_PROGRAM:
        memcpy(sim_clip + at, data, len);
        return true;
      case FLASH_ERASE:
        break;
    }
  }
  memset(sim_clip + at, 0xFF, PAGE);
  memcpy(sim_clip + at, data, len);
  return true;
}
