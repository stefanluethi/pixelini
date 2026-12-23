#pragma once
#include <stdbool.h>

/* Loads a clip over the serial port, as described in docs/interfaces.md. */

/* Lets the first incoming byte wake the chip from EM2. */
void loader_init(void);

/* For the GPIO interrupt handler. */
void loader_on_gpio_irq(void);

/* True once serial traffic has been seen. */
bool loader_requested(void);

/* Talks to the PC until it is done or silent. Returns true if the clip in flash
 * may have changed; the display then shows the loading screen. */
bool loader_run(void);
