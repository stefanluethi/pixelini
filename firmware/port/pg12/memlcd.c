#include "memlcd.h"
#include "board.h"
#include "em_device.h"
#include "power.h"
#include <stdbool.h>

/* STK3402 wiring: PC6 SI, PC8 SCLK, PD14 SCS, PD13 EXTCOMIN, PD15 display enable */
#define PORT_C 2
#define PORT_D 3
#define PIN_SI 6
#define PIN_SCLK 8
#define PIN_EXTCOMIN 13
#define PIN_SCS 14
#define PIN_ENABLE 15

#define DMA_CH 0
#define SCLK_HZ 1000000u      /* panel maximum is 1.1 MHz */
#define LFXO_HZ 32768u
#define EXTCOMIN_HZ 60u       /* panel range is 54..65 Hz */

static volatile bool dma_done;

static void pin_output(unsigned port, unsigned pin)
{
  GPIO->P[port].DOUT &= ~(1u << pin);
  volatile uint32_t *mode = pin < 8 ? &GPIO->P[port].MODEL : &GPIO->P[port].MODEH;
  unsigned shift = (pin % 8) * 4;
  *mode = (*mode & ~(0xFu << shift)) | (_GPIO_P_MODEL_MODE0_PUSHPULL << shift);
}

static unsigned cpu_mhz;

/* At least `us` microseconds: one round takes 3 cycles or more. */
static void delay_us(unsigned us)
{
  for (unsigned n = us * cpu_mhz / 3 + 1; n; n--) {
    __NOP();
  }
}

/* The panel needs its polarity inverted constantly or it degrades. LETIMER0
 * pulses EXTCOMIN by itself, including in EM2, with no CPU involvement.
 * Needs the 32 kHz crystal that ticks_init() starts. */
static void extcomin_start(void)
{
  CMU->LFACLKSEL = CMU_LFACLKSEL_LFA_LFXO;
  CMU->LFAPRESC0 = CMU_LFAPRESC0_LETIMER0_DIV1;
  CMU->LFACLKEN0 |= CMU_LFACLKEN0_LETIMER0;
  while (CMU->SYNCBUSY & (CMU_SYNCBUSY_LFACLKEN0 | CMU_SYNCBUSY_LFAPRESC0)) {
  }

  LETIMER0->CTRL = LETIMER_CTRL_REPMODE_FREE | LETIMER_CTRL_COMP0TOP | LETIMER_CTRL_UFOA0_PULSE;
  LETIMER0->COMP0 = (LFXO_HZ + EXTCOMIN_HZ / 2) / EXTCOMIN_HZ - 1;
  LETIMER0->REP0 = 1; /* outputs are only active while this is non-zero */
  LETIMER0->ROUTELOC0 = LETIMER_ROUTELOC0_OUT0LOC_LOC21; /* PD13 */
  LETIMER0->ROUTEPEN = LETIMER_ROUTEPEN_OUT0PEN;
  while (LETIMER0->SYNCBUSY) {
  }
  LETIMER0->CMD = LETIMER_CMD_START;
  while (LETIMER0->SYNCBUSY) {
  }
}

void memlcd_set_clock(uint32_t hz)
{
  cpu_mhz = hz / 1000000u;
  /* Whole-number divider, rounded so SCLK never exceeds SCLK_HZ. */
  USART1->CLKDIV = ((hz + 2 * SCLK_HZ - 1) / (2 * SCLK_HZ) - 1) * 256;
}

void memlcd_init(void)
{
  CMU->HFBUSCLKEN0 |= CMU_HFBUSCLKEN0_GPIO | CMU_HFBUSCLKEN0_LE | CMU_HFBUSCLKEN0_LDMA;
  CMU->CTRL |= CMU_CTRL_HFPERCLKEN;
  CMU->HFPERCLKEN0 |= CMU_HFPERCLKEN0_USART1;

  pin_output(PORT_C, PIN_SI);
  pin_output(PORT_C, PIN_SCLK);
  pin_output(PORT_D, PIN_SCS);
  pin_output(PORT_D, PIN_EXTCOMIN);
  pin_output(PORT_D, PIN_ENABLE);

  /* SPI mode 0, LSB first. */
  USART1->CTRL = USART_CTRL_SYNC | USART_CTRL_CLKPOL_IDLELOW | USART_CTRL_CLKPHA_SAMPLELEADING
                 | USART_CTRL_TXBIL_EMPTY;
  USART1->FRAME = USART_FRAME_DATABITS_EIGHT;
  memlcd_set_clock(HFCLK_HZ);
  USART1->ROUTELOC0 = USART_ROUTELOC0_TXLOC_LOC11 | USART_ROUTELOC0_CLKLOC_LOC11;
  USART1->ROUTEPEN = USART_ROUTEPEN_TXPEN | USART_ROUTEPEN_CLKPEN;
  USART1->CMD = USART_CMD_MASTEREN | USART_CMD_TXEN;

  LDMA->CTRL = 0; /* no fixed-priority channels */
  LDMA->IFC = 1u << DMA_CH;
  LDMA->IEN = 1u << DMA_CH;
  NVIC_ClearPendingIRQ(LDMA_IRQn);
  NVIC_EnableIRQ(LDMA_IRQn);

  /* Clear the pixel memory before switching the panel on. */
  static const uint8_t clear[2] __attribute__((aligned(2))) = { 0x04, 0x00 };
  memlcd_send(clear, sizeof clear);
  delay_us(30);
  GPIO->P[PORT_D].DOUT |= 1u << PIN_ENABLE;
  delay_us(30);
  extcomin_start();
}

void LDMA_IRQHandler(void)
{
  LDMA->IFC = LDMA->IF;
  dma_done = true;
}

void memlcd_send(const void *data, size_t bytes)
{
  GPIO->P[PORT_D].DOUT |= 1u << PIN_SCS;
  delay_us(6);

  dma_done = false;
  USART1->CMD = USART_CMD_CLEARTX;
  LDMA->CH[DMA_CH].REQSEL = LDMA_CH_REQSEL_SOURCESEL_USART1 | LDMA_CH_REQSEL_SIGSEL_USART1TXBL;
  LDMA->CH[DMA_CH].CFG = 0;
  LDMA->CH[DMA_CH].LOOP = 0;
  LDMA->CH[DMA_CH].CTRL = LDMA_CH_CTRL_STRUCTTYPE_TRANSFER | LDMA_CH_CTRL_SIZE_HALFWORD
                          | LDMA_CH_CTRL_SRCINC_ONE | LDMA_CH_CTRL_DSTINC_NONE
                          | LDMA_CH_CTRL_BLOCKSIZE_UNIT1 | LDMA_CH_CTRL_DONEIFSEN
                          | LDMA_CH_CTRL_IGNORESREQ
                          | ((uint32_t)(bytes / 2 - 1) << _LDMA_CH_CTRL_XFERCNT_SHIFT);
  LDMA->CH[DMA_CH].SRC = (uint32_t)data;
  LDMA->CH[DMA_CH].DST = (uint32_t)&USART1->TXDOUBLE;
  LDMA->CH[DMA_CH].LINK = 0;
  LDMA->CHDONE = 0;
  LDMA->CHEN = 1u << DMA_CH;

  __disable_irq();
  while (!dma_done) {
    power_sleep_em1();
    __enable_irq(); /* let the pending handler run */
    __ISB();
    __disable_irq();
  }
  __enable_irq();

  /* The last bytes are still shifting out (at most ~32 us). */
  while (!(USART1->STATUS & USART_STATUS_TXIDLE)) {
  }
  delay_us(2);
  GPIO->P[PORT_D].DOUT &= ~(1u << PIN_SCS);
  delay_us(6);
}
