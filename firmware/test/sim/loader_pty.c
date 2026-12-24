/* The firmware's loader on a pseudo terminal, to test it together with the PC tool:
 * loader_pty <terminal> <file for the flash contents>. Ends after one complete transfer. */
#include "../../src/clip.h"
#include "../check.h"
#include "board.h"
#include "loader.h"
#include "memlcd.h"
#include "power.h"
#include "serial.h"
#include "ticks.h"
#include <fcntl.h>
#include <poll.h>
#include <time.h>
#include <unistd.h>

static int line;

uint32_t ticks_now(void)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return (uint32_t)((uint64_t)t.tv_sec * 32768u + (uint64_t)t.tv_nsec * 32768u / 1000000000u);
}

event_t events_take(void) { return EVENT_NONE; }
bool ticks_sleep_until(uint32_t when) { (void)when; return true; }
void power_fast(bool on) { (void)on; }
void memlcd_set_clock(uint32_t hz) { (void)hz; }
void memlcd_send(const void *data, size_t bytes) { (void)data; (void)bytes; }
void serial_start(void) {}
void serial_stop(void) {}
void serial_rearm(void) {}

bool serial_receive(uint8_t *p, uint32_t n, uint32_t timeout)
{
  while (n) {
    struct pollfd wait = { .fd = line, .events = POLLIN };
    if (poll(&wait, 1, (int)(timeout * 125u / 4096u) + 1) <= 0) {
      return false;
    }
    ssize_t got = read(line, p, n);
    CHECK(got > 0);
    p += got;
    n -= (uint32_t)got;
  }
  return true;
}

void serial_send(const uint8_t *p, uint32_t n)
{
  CHECK(write(line, p, n) == (ssize_t)n);
}

int main(int argc, char **argv)
{
  CHECK(argc == 3);
  line = open(argv[1], O_RDWR | O_NOCTTY);
  CHECK(line >= 0);
  alarm(60);
  while (loader_run() != LOAD_DONE) {
  }
  FILE *file = fopen(argv[2], "wb");
  CHECK(file != NULL);
  CHECK(fwrite(sim_clip, 1, sizeof sim_clip, file) == sizeof sim_clip && fclose(file) == 0);
  return 0;
}
