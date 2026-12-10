# cc1101.py - minimal TI CC1101 driver for 433.92 MHz OOK in asynchronous serial mode (MicroPython, ESP32)
# GDO0 = TX data input (driven by the ESP32 RMT), GDO2 = RX demodulated data output.
from machine import Pin, SPI
import time

FXOSC = 26000000

# register addresses
IOCFG2, IOCFG1, IOCFG0, FIFOTHR = 0x00, 0x01, 0x02, 0x03
PKTCTRL1, PKTCTRL0, FSCTRL1, FSCTRL0 = 0x07, 0x08, 0x0B, 0x0C
FREQ2, FREQ1, FREQ0 = 0x0D, 0x0E, 0x0F
MDMCFG4, MDMCFG3, MDMCFG2, MDMCFG1, MDMCFG0, DEVIATN = 0x10, 0x11, 0x12, 0x13, 0x14, 0x15
MCSM2, MCSM1, MCSM0, FOCCFG, BSCFG = 0x16, 0x17, 0x18, 0x19, 0x1A
AGCCTRL2, AGCCTRL1, AGCCTRL0 = 0x1B, 0x1C, 0x1D
FREND1, FREND0, FSCAL3, FSCAL2, FSCAL1, FSCAL0 = 0x21, 0x22, 0x23, 0x24, 0x25, 0x26
TEST2, TEST1, TEST0 = 0x2C, 0x2D, 0x2E
PATABLE = 0x3E
# strobes
SRES, SCAL, SRX, STX, SIDLE, SFRX, SFTX = 0x30, 0x33, 0x34, 0x35, 0x36, 0x3A, 0x3B
# status registers (read with burst bit)
PARTNUM, VERSION, RSSI, MARCSTATE = 0x30, 0x31, 0x34, 0x35


def freq_regs(hz):
    f = int(round(hz * 65536 / FXOSC))
    return (f >> 16) & 0xFF, (f >> 8) & 0xFF, f & 0xFF


class CC1101:
    def __init__(self, sck=12, mosi=11, miso=13, cs=10, gdo0=14, gdo2=5, freq=433920000):
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.spi = SPI(1, baudrate=1000000, polarity=0, phase=0, sck=Pin(sck), mosi=Pin(mosi), miso=Pin(miso))
        self.gdo0_pin = gdo0
        self.gdo2 = Pin(gdo2, Pin.IN)
        self.freq = freq
        self.ok = False
        self.version = 0
        try:
            self.reset()
            self.version = self.status(VERSION)
            self.ok = self.version in (0x04, 0x14)
            if self.ok:
                self.config()
        except Exception:
            self.ok = False

    # ---- low level
    def _sel(self):
        self.cs.value(0)
        time.sleep_us(20)

    def strobe(self, s):
        self._sel()
        self.spi.write(bytes((s,)))
        self.cs.value(1)

    def write(self, addr, val):
        self._sel()
        self.spi.write(bytes((addr, val)))
        self.cs.value(1)

    def write_burst(self, addr, data):
        self._sel()
        self.spi.write(bytes((addr | 0x40,)) + bytes(data))
        self.cs.value(1)

    def read(self, addr):
        self._sel()
        buf = bytearray(2)
        self.spi.write_readinto(bytes((addr | 0x80, 0)), buf)
        self.cs.value(1)
        return buf[1]

    def status(self, addr):
        self._sel()
        buf = bytearray(2)
        self.spi.write_readinto(bytes((addr | 0xC0, 0)), buf)
        self.cs.value(1)
        return buf[1]

    def reset(self):
        self.cs.value(1); time.sleep_us(30)
        self.cs.value(0); time.sleep_us(30)
        self.cs.value(1); time.sleep_us(45)
        self.strobe(SRES)
        time.sleep_ms(2)

    # ---- configuration: ASK/OOK, async serial mode, ~200 kHz RX bandwidth
    def config(self):
        f2, f1, f0 = freq_regs(self.freq)
        regs = (
            (IOCFG2, 0x0D),      # GDO2: async serial data output (RX)
            (IOCFG0, 0x2E),      # GDO0: high-Z (used as TX data input)
            (FIFOTHR, 0x47),
            (PKTCTRL1, 0x00),
            (PKTCTRL0, 0x32),    # async serial mode, infinite length, no CRC
            (FSCTRL1, 0x06),
            (FSCTRL0, 0x00),
            (FREQ2, f2), (FREQ1, f1), (FREQ0, f0),
            (MDMCFG4, 0x87),     # RX BW ~203 kHz
            (MDMCFG3, 0x32),
            (MDMCFG2, 0x30),     # ASK/OOK, no preamble/sync detection
            (MDMCFG1, 0x02),
            (MDMCFG0, 0xF8),
            (DEVIATN, 0x15),
            (MCSM1, 0x30),
            (MCSM0, 0x18),       # auto-calibrate when leaving IDLE
            (FOCCFG, 0x16),
            (BSCFG, 0x6C),
            (AGCCTRL2, 0x03),    # recommended OOK AGC settings (TI DN022)
            (AGCCTRL1, 0x00),
            (AGCCTRL0, 0x91),
            (FREND1, 0x56),
            (FREND0, 0x11),      # OOK: PATABLE[0] = off, PATABLE[1] = on
            (FSCAL3, 0xE9), (FSCAL2, 0x2A), (FSCAL1, 0x00), (FSCAL0, 0x1F),
            (TEST2, 0x81), (TEST1, 0x35), (TEST0, 0x09),
        )
        for a, v in regs:
            self.write(a, v)
        self.write_burst(PATABLE, (0x00, 0xC0, 0, 0, 0, 0, 0, 0))   # 0xC0 ~ +10 dBm at 433 MHz
        self.strobe(SIDLE)
        self.strobe(SCAL)
        time.sleep_ms(1)

    def idle(self):
        self.strobe(SIDLE)

    def rx(self):
        self.strobe(SIDLE)
        self.strobe(SFRX)
        self.strobe(SRX)

    def tx(self):
        self.strobe(SIDLE)
        self.strobe(STX)

    def rssi_dbm(self):
        r = self.status(RSSI)
        if r >= 128:
            r -= 256
        return r / 2 - 74
