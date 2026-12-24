#include "i2c.h"
#include "board.h"
#include "em_cmu.h"
#include "em_gpio.h"
#include "em_i2c.h"
#include "ticks.h"

/* I2C1, as I2C0 would keep one more power domain on in EM2. */
#define BUS I2C1
#define BUS_INDEX 1
/* emlib needs one call per bus event; the longest transfer has about 25. The rest is waiting: at
 * 4 MHz this limit is reached after some 20 ms or more. */
#define TRIES 3000

static void enable(void)
{
  CMU_ClockEnable(cmuClock_I2C1, true);
  I2C_Init_TypeDef init = I2C_INIT_DEFAULT; /* 100 kHz */
  I2C_Init(BUS, &init);
  GPIO->I2CROUTE[BUS_INDEX].SDAROUTE = (I2C_PORT << _GPIO_I2C_SDAROUTE_PORT_SHIFT)
                                       | (I2C_SDA << _GPIO_I2C_SDAROUTE_PIN_SHIFT);
  GPIO->I2CROUTE[BUS_INDEX].SCLROUTE = (I2C_PORT << _GPIO_I2C_SCLROUTE_PORT_SHIFT)
                                       | (I2C_SCL << _GPIO_I2C_SCLROUTE_PIN_SHIFT);
  GPIO->I2CROUTE[BUS_INDEX].ROUTEEN = GPIO_I2C_ROUTEEN_SDAPEN | GPIO_I2C_ROUTEEN_SCLPEN;
  BUS->CMD = I2C_CMD_ABORT; /* it can't know whether the bus is free */
}

static void wait_half_bit(void)
{
  for (unsigned n = HFCLK_HZ / 1000000u * 5u / 3u + 1u; n; n--) { /* 5 us */
    __NOP();
  }
}

/* A sensor that was interrupted while answering may hold SDA low until it gets its clocks. */
static void free_bus(void)
{
  GPIO->I2CROUTE[BUS_INDEX].ROUTEEN = 0;
  for (int i = 0; i < 9 && !GPIO_PinInGet(I2C_PORT, I2C_SDA); i++) {
    GPIO_PinOutClear(I2C_PORT, I2C_SCL);
    wait_half_bit();
    GPIO_PinOutSet(I2C_PORT, I2C_SCL);
    wait_half_bit();
  }
  /* Stop: SDA rises while SCL is high. */
  GPIO_PinOutClear(I2C_PORT, I2C_SCL);
  GPIO_PinOutClear(I2C_PORT, I2C_SDA);
  wait_half_bit();
  GPIO_PinOutSet(I2C_PORT, I2C_SCL);
  wait_half_bit();
  GPIO_PinOutSet(I2C_PORT, I2C_SDA);
  wait_half_bit();
}

/* PWM at 125 kHz, smoothed by the 100 ohm and 1.1 uF on the board (0.1 ms). In 32 steps of 0.24 ms, so the
 * supply takes about 7 ms to 90 %; the sensor asks for at least 4 ms. */
#define RAMP_STEPS 32u
#define RAMP_STEP_TICKS 8u

static void timer_sync(void)
{
  while (TIMER0->STATUS & TIMER_STATUS_SYNCBUSY) {
  }
}

static void ramp_up(void)
{
  CMU_ClockEnable(cmuClock_TIMER0, true);
  TIMER0->EN_CLR = TIMER_EN_EN;
  TIMER0->CFG = TIMER_CFG_MODE_UP | TIMER_CFG_CLKSEL_PRESCEM01GRPACLK;
  TIMER0->CC[0].CFG = TIMER_CC_CFG_MODE_PWM;
  TIMER0->EN_SET = TIMER_EN_EN;
  timer_sync();
  TIMER0->TOP = RAMP_STEPS - 1;
  TIMER0->CNT = 0;
  TIMER0->CC[0].OC = 0;
  GPIO->TIMERROUTE[0].CC0ROUTE = (MOTION_SUPPLY_PORT << _GPIO_TIMER_CC0ROUTE_PORT_SHIFT)
                                 | (MOTION_SUPPLY << _GPIO_TIMER_CC0ROUTE_PIN_SHIFT);
  GPIO->TIMERROUTE[0].ROUTEEN = GPIO_TIMER_ROUTEEN_CC0PEN;
  timer_sync();
  TIMER0->CMD = TIMER_CMD_START;

  /* Awake, as the timer stops in EM2. The last step is always high: the value is above TOP. */
  uint32_t next = ticks_now();
  for (uint32_t high = 1; high <= RAMP_STEPS; high++) {
    TIMER0->CC[0].OCB = high;
    next += RAMP_STEP_TICKS;
    while ((int32_t)(ticks_now() - next) < 0) {
    }
  }

  /* From here on the pin's own output keeps the level, also in EM2. */
  GPIO_PinOutSet(MOTION_SUPPLY_PORT, MOTION_SUPPLY);
  GPIO->TIMERROUTE[0].ROUTEEN = 0;
  TIMER0->CMD = TIMER_CMD_STOP;
  timer_sync();
  TIMER0->EN_CLR = TIMER_EN_EN;
  CMU_ClockEnable(cmuClock_TIMER0, false);
}

void i2c_power(bool on)
{
  CMU_ClockEnable(cmuClock_GPIO, true);
  GPIO->I2CROUTE[BUS_INDEX].ROUTEEN = 0;
  /* The lines are open drain, with 10k to the sensor's supply. While that is off they are low, so that they
   * can't feed the sensor; then they rise with it. */
  if (!on) {
    GPIO_PinModeSet(I2C_PORT, I2C_SCL, gpioModeWiredAnd, 0);
    GPIO_PinModeSet(I2C_PORT, I2C_SDA, gpioModeWiredAnd, 0);
    GPIO_PinModeSet(MOTION_SUPPLY_PORT, MOTION_SUPPLY, gpioModePushPull, 0);
    return;
  }
  GPIO_PinOutSet(I2C_PORT, I2C_SCL);
  GPIO_PinOutSet(I2C_PORT, I2C_SDA);
  ramp_up();
  free_bus();
  enable();
}

static bool transfer(I2C_TransferSeq_TypeDef *seq)
{
  I2C_TransferReturn_TypeDef result = I2C_TransferInit(BUS, seq);
  for (unsigned n = TRIES; result == i2cTransferInProgress && n; n--) {
    result = I2C_Transfer(BUS);
  }
  if (result == i2cTransferDone) {
    return true;
  }
  free_bus();
  enable();
  return false;
}

bool i2c_write(uint8_t address, uint8_t reg, uint8_t value)
{
  uint8_t data[2] = { reg, value };
  I2C_TransferSeq_TypeDef seq = {
    .addr = (uint16_t)(address << 1), .flags = I2C_FLAG_WRITE, .buf[0] = { data, sizeof data },
  };
  return transfer(&seq);
}

bool i2c_read(uint8_t address, uint8_t reg, uint8_t *data, uint8_t len)
{
  I2C_TransferSeq_TypeDef seq = {
    .addr = (uint16_t)(address << 1), .flags = I2C_FLAG_WRITE_READ, .buf = { { &reg, 1 }, { data, len } },
  };
  return transfer(&seq);
}
