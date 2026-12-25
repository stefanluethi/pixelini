#include "check.h"
#include "flashplan.h"
#include <stdbool.h>
#include <string.h>

#define PAGE 8192u
#define BLOCK 2048u
#define PAGES 4u

static uint8_t flash[PAGES * PAGE];
static bool programmed[PAGES * PAGE / 4]; /* words written since the last erase */
static unsigned erases;

static bool write_block(uint32_t at, const uint8_t *data, uint32_t len)
{
  uint32_t offset = at % PAGE;
  switch (flash_plan(flash + at - offset, PAGE, offset, data, len)) {
    case FLASH_KEEP:
      CHECK(memcmp(flash + at, data, len) == 0);
      return true;
    case FLASH_REFUSE:
      return false;
    case FLASH_ERASE:
      CHECK(offset == 0);
      memset(flash + at, 0xFF, PAGE);
      memset(programmed + at / 4, 0, PAGE / 4);
      erases++;
      break;
    case FLASH_PROGRAM:
      break;
  }
  for (uint32_t i = 0; i < len; i++) {
    CHECK(i % 4 || !programmed[(at + i) / 4]); /* no word is written twice */
    programmed[(at + i) / 4] = true;
    flash[at + i] &= data[i];
  }
  CHECK(memcmp(flash + at, data, len) == 0);
  return true;
}

static void transfer(const uint8_t *clip, uint32_t size, uint32_t stop_after, unsigned repeats)
{
  for (uint32_t at = 0; at < size && at < stop_after; at += BLOCK) {
    uint32_t len = size - at < BLOCK ? size - at : BLOCK;
    for (unsigned i = 0; i <= repeats; i++) {
      unsigned before = erases;
      CHECK(write_block(at, clip + at, len));
      CHECK(i == 0 || erases == before);
    }
  }
}

int main(void)
{
  static uint8_t a[sizeof flash], b[sizeof flash];
  srand(1);
  for (size_t i = 0; i < sizeof a; i++) {
    a[i] = (uint8_t)rand();
    b[i] = (uint8_t)rand();
    flash[i] = (uint8_t)rand(); /* leftovers of some other firmware */
    programmed[i / 4] = true;
  }
  memset(a + 3 * BLOCK, 0xFF, 2 * BLOCK); /* blocks that look erased */
  memcpy(b, a, BLOCK); /* two clips that start the same */

  for (int round = 0; round < 200; round++) {
    const uint8_t *clip = rand() % 2 ? a : b;
    uint32_t size = 4u + 4u * ((uint32_t)rand() % (sizeof flash / 4));
    transfer(clip, size, (uint32_t)rand() % sizeof flash, (unsigned)rand() % 3); /* interrupted */
    transfer(clip, size, sizeof flash, (unsigned)rand() % 3);
    CHECK(memcmp(flash, clip, size) == 0);
  }

  /* A block from the middle without its page's start can't be written over old data. */
  memset(flash, 0x55, sizeof flash);
  CHECK(!write_block(BLOCK, a + BLOCK, BLOCK));
  CHECK(flash[BLOCK] == 0x55);
  puts("all passed");
  return 0;
}
