#pragma once

/* Starter kit STK3402 with the EFM32PG12B500. */

/* No motion sensor, no off state, no safe mode. */
#define BOARD_WEARABLE 0
#define BOARD_UPSIDE_DOWN 0

/* Core and peripheral clock. 4 MHz suits video, where the CPU only starts DMA
 * transfers and the display takes at most 1.1 MHz. */
#define HFCLK_HZ 4000000u
#define HFCLK_FAST_HZ 19000000u

/* The clip's place in flash, after the firmware. */
#define CLIP_ADDRESS 0x00010000u
#define CLIP_MAX_BYTES 0x000F0000u
