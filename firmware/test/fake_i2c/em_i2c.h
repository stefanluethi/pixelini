#pragma once
/* Just enough of the vendor's library to run the BG22's I2C driver on the PC. */
#include <stdbool.h>
#include <stdint.h>

typedef struct { volatile uint32_t CTRL_SET, CTRL_CLR, CMD; } I2C_TypeDef;
extern I2C_TypeDef fake_i2c;
#define I2C1 (&fake_i2c)
#define I2C_CTRL_CORERST 1u
#define I2C_CMD_ABORT 0x20u

typedef struct { int unused; } I2C_Init_TypeDef;
#define I2C_INIT_DEFAULT { 0 }
void I2C_Init(I2C_TypeDef *bus, const I2C_Init_TypeDef *init);

typedef enum { i2cTransferInProgress = 1, i2cTransferDone = 0, i2cTransferNack = -1 } I2C_TransferReturn_TypeDef;
typedef struct {
  uint16_t addr, flags;
  struct { uint8_t *data; uint16_t len; } buf[2];
} I2C_TransferSeq_TypeDef;
#define I2C_FLAG_WRITE 1
#define I2C_FLAG_WRITE_READ 4
I2C_TransferReturn_TypeDef I2C_TransferInit(I2C_TypeDef *bus, I2C_TransferSeq_TypeDef *seq);
I2C_TransferReturn_TypeDef I2C_Transfer(I2C_TypeDef *bus);

typedef struct { volatile uint32_t SDAROUTE, SCLROUTE, ROUTEEN; } i2c_route_t;
typedef struct { i2c_route_t I2CROUTE[2]; } gpio_t;
extern gpio_t fake_gpio;
#define GPIO (&fake_gpio)
#define _GPIO_I2C_SDAROUTE_PORT_SHIFT 0
#define _GPIO_I2C_SDAROUTE_PIN_SHIFT 16
#define _GPIO_I2C_SCLROUTE_PORT_SHIFT 0
#define _GPIO_I2C_SCLROUTE_PIN_SHIFT 16
#define GPIO_I2C_ROUTEEN_SDAPEN 2u
#define GPIO_I2C_ROUTEEN_SCLPEN 1u
#define gpioPortA 0u
#define gpioPortB 1u
#define gpioPortC 2u
#define GPIO_PinModeSet(port, pin, mode, out) ((void)0)
#define GPIO_PinOutSet(port, pin) ((void)0)
#define GPIO_PinOutClear(port, pin) ((void)0)
#define GPIO_PinInGet(port, pin) 1u
#define CMU_ClockEnable(clock, on) ((void)0)
#define __NOP() ((void)0)
