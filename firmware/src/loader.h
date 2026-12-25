#pragma once
/* Loads a clip over the serial port, as described in docs/interfaces.md. Call it when
 * serial_requested(). Talks to the PC until it is done or silent. */
typedef enum {
  LOAD_NOTHING, /* no request came: noise, or a PC that gave up */
  LOAD_CHANGED, /* the clip in flash may have changed; the display shows the loading screen */
  LOAD_DONE,    /* the same, and a complete new clip has arrived */
} load_result_t;
load_result_t loader_run(void);

/* Draws the empty loading screen. */
void loader_show_waiting(void);
