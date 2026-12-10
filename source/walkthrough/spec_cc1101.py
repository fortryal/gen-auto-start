INTRO = """
The driver for the CC1101 radio chip inside the E07-400M10S module. The ESP32 talks to it over SPI (a 4-wire serial link) to set it up and switch it between idle, receive and transmit. The code itself never goes through SPI: the chip runs in "asynchronous serial" mode, where the ESP32 drives the transmit data straight onto pin GDO0 and reads the received signal straight off GDO2.
"""

BLOCKS = [
("Header and the crystal", 1, 6, """
The chip's crystal runs at 26 MHz (`FXOSC`); frequencies are set as fractions of it.
"""),
("Register names", 8, 21, """
The chip is set up by writing numbers to its registers (numbered settings inside it). These lines give the register numbers names, so the setup below is readable. "Strobes" are one-byte commands: reset, calibrate, receive, transmit, idle, and flush the receive and transmit buffers. The status registers report the chip's part number, version, signal strength (RSSI) and state.
"""),
("Frequency to register values", 24, 26, """
The frequency is set as frequency × 65536 ÷ 26 MHz, split over three registers. 433.92 MHz gives 1 093 745, about 0x10B071.
"""),
("Starting the chip", 29, 45, """
Sets up chip select (high = not selected), the SPI link at 1 MHz, and GDO2 as an input. Then resets the chip and reads its version: 0x04 or 0x14 means a real CC1101 answered, so `ok` is True and the setup registers are written. Any error leaves `ok` False (and the radio reports "no CC1101"). The `gdo2=5` default is overridden: `gas_hw` passes pin 21.
"""),
("Talking to the chip", 47, 79, """
Every exchange pulls chip select low (and waits 20 µs for the chip to be ready), sends the bytes, then sets it high again.
- **`strobe`**: one command byte.
- **`write`**: register number, then value.
- **`write_burst`**: several values from one register onward (adds 0x40 to the address).
- **`read`**: adds 0x80 to the address to read a register.
- **`status`**: adds 0xC0 to read a status register.
"""),
("Reset", 81, 86, """
The chip's power-on reset sequence from its datasheet: toggle chip select, then send the reset command and wait 2 ms.
"""),
("Setup for 433 MHz OOK", 88, 123, """
The values for on/off (OOK) remotes at 433.92 MHz:
- GDO2 outputs the received data; GDO0 is left free for the transmit data.
- Asynchronous serial mode, no packet handling or checksum: the chip just passes the on/off signal through.
- Receive bandwidth about 203 kHz, OOK, no preamble or sync word search (remotes don't use them).
- Auto-calibrate when leaving idle; the receive gain settings TI recommends for OOK (note DN022); front-end and calibration values from TI's settings tool.
- The power table: entry 0 = off (0x00), entry 1 = on (0xC0, about +10 dBm, around 10 mW). In OOK the chip switches between them with the data.
- Finally idle, calibrate, and wait 1 ms.
"""),
("Idle, receive, transmit", 125, 135, """
- **`idle`**: stop receiving or transmitting.
- **`rx`**: go idle, empty the receive buffer, start receiving. GDO2 then follows the received signal.
- **`tx`**: go idle, start transmitting. The RMT then drives GDO0 with the code.
"""),
("Signal strength", 137, 141, """
Reads the received signal strength and converts it to dBm (the datasheet formula: value ÷ 2 − 74). Not used by the controller at the moment.
"""),
]
