#pragma once

/* Must be called at least every 20 s, or the chip restarts. ticks_sleep_until() and serial_receive()
 * do that. Takes a few milliseconds. */
void watchdog_feed(void);
