#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Two buttons and something to move left and right with:
 * - STK3402: BTN0, BTN1 and the touch slider
 * - own board: buttons A and B, and tilting the device
 * Buttons work by interrupt, also in EM2. Moving must be polled. */
enum { BUTTON_0 = 1, BUTTON_1 = 2 };

/* Call after ticks_init(). */
void input_init(void);

/* Buttons pressed since the last call. */
uint32_t input_take_presses(void);

/* True once after BTN0 has been held for 1.5 s. */
bool input_take_long_press(void);

/* The buttons pressed at this moment. */
uint32_t input_down(void);

/* Call move_start() when a game starts. Don't touch the slider meanwhile. */
void move_start(void);
void move_stop(void);

/* Returns -1 left, 1 right, 0 neither. Takes about 3 ms in EM1 on the STK. */
int move_read(void);
