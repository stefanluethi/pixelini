/* The BG22's I2C driver. Its pins only work while the chip is awake, so outside of transfers the bus controller
 * must be held in reset: after the start, after every transfer and after a failed one. */
#include "check.h"
#include "em_i2c.h"
#include "i2c.h"
#include <stdio.h>

I2C_TypeDef fake_i2c;
gpio_t fake_gpio;
static I2C_TransferReturn_TypeDef outcome;
static bool in_reset;
static int transfers;

/* Applies what the driver wrote since the last look. It never writes both without a look in between. */
static void look(void)
{
  CHECK(!(fake_i2c.CTRL_SET && fake_i2c.CTRL_CLR));
  if (fake_i2c.CTRL_SET | fake_i2c.CTRL_CLR) {
    CHECK((fake_i2c.CTRL_SET | fake_i2c.CTRL_CLR) == I2C_CTRL_CORERST);
    in_reset = fake_i2c.CTRL_SET;
  }
  fake_i2c.CTRL_SET = fake_i2c.CTRL_CLR = 0;
}

void I2C_Init(I2C_TypeDef *bus, const I2C_Init_TypeDef *init)
{
  (void)bus;
  (void)init;
}

I2C_TransferReturn_TypeDef I2C_TransferInit(I2C_TypeDef *bus, I2C_TransferSeq_TypeDef *seq)
{
  (void)seq;
  look();
  CHECK(!in_reset);
  CHECK(bus->CMD == I2C_CMD_ABORT); /* else it takes the bus for busy after the reset */
  bus->CMD = 0;
  transfers++;
  return i2cTransferInProgress;
}

I2C_TransferReturn_TypeDef I2C_Transfer(I2C_TypeDef *bus)
{
  (void)bus;
  look();
  CHECK(!in_reset);
  return outcome;
}

static void check_asleep(void)
{
  look();
  CHECK(in_reset);
}

int main(void)
{
  i2c_power(false);
  i2c_power(true);
  check_asleep(); /* the chip sleeps while the sensor starts */

  uint8_t data[6];
  for (int i = 0; i < 3; i++) {
    outcome = i2cTransferDone;
    CHECK(i2c_read(0x19, 0x28, data, sizeof data));
    check_asleep();
    CHECK(i2c_write(0x19, 0x20, 0));
    check_asleep();
    outcome = i % 2 ? i2cTransferInProgress : i2cTransferNack; /* also one that never ends */
    CHECK(!i2c_read(0x19, 0x28, data, sizeof data));
    check_asleep();
  }
  CHECK(transfers == 9);
  puts("ok");
}
