#pragma once
#include <stdbool.h>

/* Loads a clip over the serial port, as described in docs/interfaces.md. Call it when
 * serial_requested(). Talks to the PC until it is done or silent. Returns true if the clip in flash
 * may have changed; the display then shows the loading screen. */
bool loader_run(void);
