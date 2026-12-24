#include "memlcd.h"
#include "board.h"
#include "em_cmu.h"
#include "em_gpio.h"
#include "em_ldma.h"
#include "em_letimer.h"
#include "em_usart.h"
#include "power.h"

#define DMA_CH 0
#define SCLK_HZ 1000000u /* panel maximum is 1.1 MHz */
#define LF_HZ 32768u
#define EXTCOMIN_HZ 60u  /* panel range is 54..65 Hz */

static volatile bool dma_done;
static unsigned cpu_mhz;

/* At least `us` microseconds: one round takes 3 cycles or more. */
static void delay_us(unsigned us)
{
  for (unsigned n = us * cpu_mhz / 3 + 1; n; n--) {
    __NOP();
  }
}

void memlcd_set_clock(uint32_t hz)
{
  cpu_mhz = hz / 1000000u;
  /* Whole-number divider, rounded so SCLK never exceeds SCLK_HZ. */
  USART0->CLKDIV = ((hz + 2 * SCLK_HZ - 1) / (2 * SCLK_HZ) - 1) * 256;
}

/* The panel needs its polarity inverted constantly or it degrades. LETIMER0 pulses
 * EXTCOMIN by itself, including in EM2. Its clock is chosen in ticks_init(). */
static void extcomin_start(void)
{
  CMU_ClockEnable(cmuClock_LETIMER0, true);
  LETIMER_Init_TypeDef init = LETIMER_INIT_DEFAULT;
  init.enable = false;
  init.ufoa0 = letimerUFOAPulse;
  init.topValue = (LF_HZ + EXTCOMIN_HZ / 2) / EXTCOMIN_HZ - 1;
  LETIMER_Init(LETIMER0, &init);
  LETIMER_RepeatSet(LETIMER0, 0, 1); /* outputs are only active while this is non-zero */
  GPIO->LETIMERROUTE[0].OUT0ROUTE = (LCD_EXTCOMIN_PORT << _GPIO_LETIMER_OUT0ROUTE_PORT_SHIFT)
                                    | (LCD_EXTCOMIN << _GPIO_LETIMER_OUT0ROUTE_PIN_SHIFT);
  GPIO->LETIMERROUTE[0].ROUTEEN = GPIO_LETIMER_ROUTEEN_OUT0PEN;
  LETIMER_SyncWait(LETIMER0);
  LETIMER_Enable(LETIMER0, true);
  LETIMER_SyncWait(LETIMER0);
}

static void extcomin_stop(void)
{
  GPIO->LETIMERROUTE[0].ROUTEEN = 0; /* back to the pin's own output, which is low */
  LETIMER_SyncWait(LETIMER0);
  LETIMER_Enable(LETIMER0, false);
  LETIMER_SyncWait(LETIMER0);
  LETIMER0->EN_CLR = LETIMER_EN_EN;
  CMU_ClockEnable(cmuClock_LETIMER0, false);
}

void memlcd_init(void)
{
  CMU_ClockEnable(cmuClock_GPIO, true);
  CMU_ClockEnable(cmuClock_USART0, true);

  GPIO_PinModeSet(LCD_SUPPLY_PORT, LCD_SUPPLY, gpioModePushPull, 0);
  GPIO_PinModeSet(LCD_EXTCOMIN_PORT, LCD_EXTCOMIN, gpioModePushPull, 0);
  GPIO_PinModeSet(LCD_PORT, LCD_SCLK, gpioModePushPull, 0);
  GPIO_PinModeSet(LCD_PORT, LCD_SI, gpioModePushPull, 0);
  GPIO_PinModeSet(LCD_PORT, LCD_SCS, gpioModePushPull, 0);
  GPIO_PinModeSet(LCD_PORT, LCD_DISP, gpioModePushPull, 0);

  USART_InitSync_TypeDef init = USART_INITSYNC_DEFAULT; /* SPI mode 0, LSB first */
  init.enable = usartEnableTx;
  init.baudrate = SCLK_HZ;
  USART_InitSync(USART0, &init);
  USART0->CTRL_SET = USART_CTRL_TXBIL_EMPTY;
  memlcd_set_clock(HFCLK_HZ);
  GPIO->USARTROUTE[0].TXROUTE = (LCD_PORT << _GPIO_USART_TXROUTE_PORT_SHIFT)
                                | (LCD_SI << _GPIO_USART_TXROUTE_PIN_SHIFT);
  GPIO->USARTROUTE[0].CLKROUTE = (LCD_PORT << _GPIO_USART_CLKROUTE_PORT_SHIFT)
                                 | (LCD_SCLK << _GPIO_USART_CLKROUTE_PIN_SHIFT);

  LDMA_Init_t dma = LDMA_INIT_DEFAULT;
  LDMA_Init(&dma);

  memlcd_power(true);
}

void memlcd_power(bool on)
{
  if (on) {
    GPIO_PinOutSet(LCD_SUPPLY_PORT, LCD_SUPPLY);
    delay_us(1000); /* 1.1 uF through the pin's resistance; the panel's logic needs its supply first */
    GPIO->USARTROUTE[0].ROUTEEN = GPIO_USART_ROUTEEN_TXPEN | GPIO_USART_ROUTEEN_CLKPEN;

    /* Clear the pixel memory before switching the panel on. */
    static const uint8_t clear[2] __attribute__((aligned(2))) = { 0x04, 0x00 };
    memlcd_send(clear, sizeof clear);
    delay_us(30);
    GPIO_PinOutSet(LCD_PORT, LCD_DISP);
    delay_us(30);
    extcomin_start();
  } else {
    /* Nothing may drive an input of the panel once its supply is gone. */
    GPIO_PinOutClear(LCD_PORT, LCD_DISP);
    extcomin_stop();
    GPIO->USARTROUTE[0].ROUTEEN = 0; /* SI and SCLK: the pins' own outputs, which are low */
    delay_us(100);
    GPIO_PinOutClear(LCD_SUPPLY_PORT, LCD_SUPPLY);
  }
}

void LDMA_IRQHandler(void)
{
  LDMA->IF_CLR = LDMA->IF;
  dma_done = true;
}

void memlcd_send(const void *data, size_t bytes)
{
  GPIO_PinOutSet(LCD_PORT, LCD_SCS);
  delay_us(6);

  dma_done = false;
  USART0->CMD = USART_CMD_CLEARTX;
  static LDMA_Descriptor_t descriptor; /* the DMA reads it after the start */
  descriptor = (LDMA_Descriptor_t)LDMA_DESCRIPTOR_SINGLE_M2P_BYTE(data, &USART0->TXDOUBLE, bytes / 2);
  descriptor.xfer.size = ldmaCtrlSizeHalf;
  descriptor.xfer.ignoreSrec = 1; /* only when both places in the buffer are free */
  LDMA_TransferCfg_t request = LDMA_TRANSFER_CFG_PERIPHERAL(ldmaPeripheralSignal_USART0_TXBL);
  LDMA_StartTransfer(DMA_CH, &request, &descriptor);

  __disable_irq();
  while (!dma_done) {
    power_sleep_em1();
    __enable_irq(); /* let the pending handler run */
    __ISB();
    __disable_irq();
  }
  __enable_irq();

  /* The last bytes are still shifting out (at most ~32 us). */
  while (!(USART0->STATUS & USART_STATUS_TXIDLE)) {
  }
  delay_us(2);
  GPIO_PinOutClear(LCD_PORT, LCD_SCS);
  delay_us(6);
}
