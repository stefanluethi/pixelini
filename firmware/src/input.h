#pragma once
#include <stdbool.h>
#include <stdint.h>

/* STK3402 controls: BTN0 (PF6), BTN1 (PF7) and the four-pad touch slider (PC0-PC3).
 * Buttons work by interrupt, also in EM2. The slider must be polled. */
enum { BUTTON_0 = 1, BUTTON_1 = 2 };

/* Call after ticks_init(). */
void input_init(void);

/* Buttons pressed since the last call. */
uint32_t input_take_presses(void);

/* True once after BTN0 has been held for 1.5 s. */
bool input_take_long_press(void);

/* Prepares the slider; call when a game starts. Don't touch it meanwhile. */
void slider_start(void);
void slider_stop(void);

/* Measures the pads, about 3 ms in EM1. Returns -1 left half, 1 right half, 0 untouched. */
int slider_read(void);
