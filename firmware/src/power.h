#pragma once

/* Call first: DC-DC converter, low voltage, slow clock, unused RAM off. */
void power_init(void);

/* Core and peripheral clock. 4 MHz suits video, where the CPU only starts DMA
 * transfers and the display takes at most 1.1 MHz. */
#define HFCLK_HZ 4000000u

/* Both return after an interrupt. Call with interrupts disabled (PRIMASK set)
 * and the wake condition already checked, so no wake-up can be missed. */
void power_sleep_em1(void); /* CPU off, fast clock on: SPI and DMA keep running */
void power_sleep_em2(void); /* only the 32 kHz domain keeps running */
