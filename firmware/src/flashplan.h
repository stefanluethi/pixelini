#pragma once
#include <stdint.h>

/* For chips whose flash pages hold several protocol blocks. */

typedef enum {
  FLASH_KEEP,    /* already there: the PC repeated a block */
  FLASH_PROGRAM, /* the space is erased */
  FLASH_ERASE,   /* erase the page, then program */
  FLASH_REFUSE,  /* neither: the block does not belong to a transfer from the start of the page */
} flash_plan_t;

/* What to do with a block. `page` is the flash page as it is now, `offset` the block's place in it. */
flash_plan_t flash_plan(const uint8_t *page, uint32_t page_size, uint32_t offset, const uint8_t *data,
                        uint32_t len);
