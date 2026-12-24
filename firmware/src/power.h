#pragma once
#include <stdbool.h>

/* Call first: DC-DC converter, low voltage, slow clock, unused RAM off. */
void power_init(void);

/* Switches between HFCLK_HZ at low voltage and HFCLK_FAST_HZ at the full voltage
 * that writing to flash needs. Don't enter EM2 while it is on. */
void power_fast(bool on);

/* Both return after an interrupt. Call with interrupts disabled (PRIMASK set)
 * and the wake condition already checked, so no wake-up can be missed. */
void power_sleep_em1(void); /* CPU off, fast clock on: SPI and DMA keep running */
void power_sleep_em2(void); /* only the 32 kHz domain keeps running */
