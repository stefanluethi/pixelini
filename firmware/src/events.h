#pragma once

/* What can end the video, the game or the off state. */
typedef enum {
  EVENT_NONE,
  EVENT_SERIAL, /* the PC wants to load a clip */
  EVENT_HOLD,   /* button 0 was held */
  EVENT_STILL,  /* the device has not moved for some minutes */
} event_t;

/* Call after every ticks_sleep_until(), also when it returned early. */
event_t events_take(void);
