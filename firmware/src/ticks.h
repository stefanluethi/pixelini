#pragma once
#include <stdbool.h>
#include <stdint.h>

/* 32768 Hz time base (RTCC) that keeps running in EM2. */
void ticks_init(void);
uint32_t ticks_now(void);

/* Set by an interrupt handler to end ticks_sleep_until() early. */
extern volatile bool ticks_wake;

/* Sleeps in EM2 until the given time and returns true, or returns false as soon
 * as ticks_wake is set, and clears it. `when` must be less than 2^31 ticks (18 h) away. */
bool ticks_sleep_until(uint32_t when);

/* Calls `handler` from interrupt context at the given time. One alarm at a time. */
void ticks_alarm(uint32_t when, void (*handler)(void));
void ticks_alarm_cancel(void);
