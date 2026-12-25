#pragma once
/* The real board's settings, but the clip lies in the simulated flash. */
#if SIM_WEARABLE
#include "../../port/bg22/board.h"
#else
#include "../../port/pg12/board.h"
#endif
#include <stdint.h>
#undef CLIP_ADDRESS
extern uint8_t sim_clip[CLIP_MAX_BYTES];
#define CLIP_ADDRESS ((uintptr_t)sim_clip)
