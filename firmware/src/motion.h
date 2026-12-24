#pragma once
#include <stdbool.h>
#include <stdint.h>

/* What the device learns from its motion sensor. If the sensor is missing or fails, everything here
 * reports "no motion known": the device then never switches off by itself, and buttons do the rest. */

/* Finds the sensor. Call after ticks_init(). */
void motion_init(void);
bool motion_available(void);

/* For the video: watches for motion at the lowest power, without waking the chip. */
void motion_watch(void);
/* True once the device has not moved for some minutes. Cheap; call it at every wake-up. */
bool motion_is_still(void);

/* For the off state: any movement wakes the chip (ticks_wake). */
void motion_watch_shake(void);
/* Call at every wake-up. If something moved, looks closer for a second or a bit more. True if it was
 * a shake. Returns early if anything else wakes the chip. */
bool motion_shaken(void);
/* When to call motion_shaken() again, at the latest. */
uint32_t motion_next_check(void);

/* For the games. The first value is valid after 0.1 s; until then the device counts as level. */
void motion_tilt_start(void);
/* -1 left, 1 right, 0 level or unknown. */
int motion_tilt(void);

/* From the port: the level of the sensor's INT1 pin, and whether its rising edge wakes the chip. */
bool motion_pin_high(void);
void motion_pin_wake(bool on);
