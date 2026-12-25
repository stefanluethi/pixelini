#pragma once
#include <stdint.h>

/* zlib CRC-32, calculated by the chip's CRC unit. */
uint32_t crc32(const uint8_t *p, uint32_t n);
