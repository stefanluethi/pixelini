#pragma once
#include <stdbool.h>
#include <stdint.h>

/* The serial protocol's block size. */
#define FLASH_BLOCK 2048u

/* Writing needs power_fast(true). */
void flash_start(void);
void flash_stop(void);

/* Writes up to one block and checks it. `address` is a multiple of FLASH_BLOCK, `len` of 4, and the
 * blocks of a clip come in ascending order. Writing the same block again is always safe. */
bool flash_write_block(uintptr_t address, const void *data, uint32_t len);
