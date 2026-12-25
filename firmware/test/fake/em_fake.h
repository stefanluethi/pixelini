#pragma once
/* Just enough of the chips' registers to run the serial drivers on the PC. The registers are plain memory,
 * set to their reset values by the test. */
#include <stdbool.h>
#include <stdint.h>

typedef struct { volatile uint32_t STATUS, CMD, CTRL, FRAME, CLKDIV, ROUTELOC0, ROUTEPEN, RXDATA, TXDATA; } uart_t;
typedef struct { volatile uint32_t DOUT, MODEL; } gpio_port_t;
typedef struct { volatile uint32_t RXROUTE, TXROUTE, ROUTEEN; } uart_route_t;
typedef struct {
  volatile uint32_t IF, IFC, IEN, EXTIPSELL, EXTIPINSELL, EXTIFALL;
  gpio_port_t P[4];
  uart_route_t EUARTROUTE[1];
} gpio_t;
typedef struct { volatile uint32_t HFBUSCLKEN0, HFPERCLKEN0; } cmu_t;
extern uart_t fake_uart;
extern gpio_t fake_gpio;
extern cmu_t fake_cmu;
#define GPIO (&fake_gpio)
#define CMU (&fake_cmu)
#define NVIC_EnableIRQ(irq) ((void)0)

/* Bits as in the vendor's headers; both chips have the first two in the same place. */
#define UART_RESET_STATUS 0x2040u /* idle, room for data, but not "transmission complete" */
#define UART_TXC 0x20u

/* EFM32PG12 */
#define USART0 (&fake_uart)
#define USART_STATUS_TXC UART_TXC
#define USART_STATUS_TXBL 0x40u
#define USART_STATUS_RXDATAV 0x80u
#define USART_CTRL_OVS_X16 0u
#define USART_FRAME_DATABITS_EIGHT 0u
#define USART_FRAME_PARITY_NONE 0u
#define USART_FRAME_STOPBITS_ONE 0u
#define USART_ROUTELOC0_TXLOC_LOC0 0u
#define USART_ROUTELOC0_RXLOC_LOC0 0u
#define USART_ROUTEPEN_TXPEN 0u
#define USART_ROUTEPEN_RXPEN 0u
#define USART_CMD_CLEARRX 0u
#define USART_CMD_CLEARTX 0u
#define USART_CMD_RXEN 0u
#define USART_CMD_TXEN 0u
#define USART_CMD_RXDIS 0u
#define USART_CMD_TXDIS 0u
#define CMU_HFBUSCLKEN0_GPIO 0u
#define CMU_HFPERCLKEN0_USART0 0u
#define _GPIO_P_MODEL_MODE0_PUSHPULL 0u
#define _GPIO_P_MODEL_MODE0_INPUTPULL 0u

/* EFR32BG22 */
#define EUART0 (&fake_uart)
#define EUSART_STATUS_TXC UART_TXC
#define EUSART_STATUS_RXFL 0x80u
typedef struct { uint32_t baudrate; } EUSART_UartInit_TypeDef;
#define EUSART_UART_INIT_DEFAULT_HF { 0 }
#define EUSART_UartInitHf(uart, init) ((void)(uart), (void)(init))
#define EUSART_Enable(uart, on) ((void)(uart))
#define EUSART_Tx(uart, byte) ((uart)->TXDATA = (byte))
#define CMU_ClockEnable(clock, on) ((void)0)
#define CMU_ClockSelectSet(clock, source) ((void)0)
#define GPIO_PinModeSet(port, pin, mode, out) ((void)0)
#define GPIO_ExtIntConfig(port, pin, number, rising, falling, on) ((void)0)
#define GPIO_IntClear(flags) ((void)(flags))
#define GPIO_IntEnable(flags) ((void)(flags))
#define GPIO_IntDisable(flags) ((void)(flags))
#define GPIO_IntGetEnabled() 0u
#define gpioPortA 0u
#define _GPIO_EUART_RXROUTE_PORT_SHIFT 0
#define _GPIO_EUART_RXROUTE_PIN_SHIFT 16
#define _GPIO_EUART_TXROUTE_PORT_SHIFT 0
#define _GPIO_EUART_TXROUTE_PIN_SHIFT 16
#define GPIO_EUART_ROUTEEN_TXPEN 1u
