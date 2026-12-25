#pragma once

/* Our own board: EFR32BG22C224F512GM32, see hardware/. */

/* Motion sensor, off state, safe mode. */
#define BOARD_WEARABLE 1
/* The display is mounted upside down. */
#define BOARD_UPSIDE_DOWN 1

/* Core and peripheral clock. 4 MHz suits video, where the CPU only starts DMA
 * transfers and the display takes at most 1.1 MHz. */
#define HFCLK_HZ 4000000u
#define HFCLK_FAST_HZ 19000000u

/* Flash: 256 KB for the firmware with a Bluetooth stack, the clip, and 24 KB reserved for settings
 * (three pages, the least that the vendor's NVM3 storage needs). */
#define CLIP_ADDRESS 0x00040000u
#define CLIP_MAX_BYTES 0x0003A000u

/* How much the right side of the display, as the viewer sees it, points down: `a` is the measured
 * x, y, z. By the layout, +x points away from the hook and +y to the viewer's left, and a side that
 * points up measures positive. TO BE CHECKED ON THE REAL BOARD; if pieces move the wrong way, change it here. */
#define BOARD_RIGHT_DOWN_MG(a) ((a)[1])

#define SERIAL_BAUD 115200u /* a dock may use 921600; the PC tool must match */

/* Wiring, checked against the netlist. Only ports A and B work in EM2. */
#define LCD_PORT gpioPortC
#define LCD_SCLK 0
#define LCD_SI 1
#define LCD_SCS 2
#define LCD_DISP 3
#define LCD_EXTCOMIN_PORT gpioPortB
#define LCD_EXTCOMIN 0
#define LCD_SUPPLY_PORT gpioPortB
#define LCD_SUPPLY 2 /* VDD, VDDA and EXTMODE of the display */

#define I2C_PORT gpioPortC
#define I2C_SDA 4
#define I2C_SCL 5

/* These wake the chip. The interrupt number equals the pin number, so all must differ. */
#define BUTTON_PORT gpioPortA
#define BUTTON_A 5
#define BUTTON_B 3
#define SERIAL_PORT gpioPortA
#define SERIAL_TX 4
#define SERIAL_RX 6
#define MOTION_PORT gpioPortB
#define MOTION_INT1 1
/* Supplies the sensor and the pull-ups of its bus through 100 ohm, with 1.1 uF behind it. */
#define MOTION_SUPPLY_PORT gpioPortA
#define MOTION_SUPPLY 0
