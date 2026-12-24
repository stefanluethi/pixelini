#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Lets the first incoming byte wake the chip from EM2. */
void serial_init(void);

/* For the GPIO interrupt handler. */
void serial_on_gpio_irq(void);

/* True once serial traffic has been seen, until serial_rearm(). */
bool serial_requested(void);
void serial_rearm(void);

/* The UART itself. It needs power_fast(true). */
void serial_start(void);
void serial_stop(void); /* waits until everything is sent */

/* Receives n bytes. False if none arrives for `timeout` ticks. */
bool serial_receive(uint8_t *p, uint32_t n, uint32_t timeout);
void serial_send(const uint8_t *p, uint32_t n);
