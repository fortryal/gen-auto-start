from schlib import *
import board as B
M = B.PINMAP
pages = []

# ---------------- Sheet 1: power
s = Sheet('Sheet 1 - Power: battery input, 5 V, USB-C power, 3.3 V, battery sense, PWR LED')
j1 = s.term(12, 90, 'J1', ['BAT+ (12-60V)', 'BAT-'])
s.w(j1[0], (20, 90)); s.res(20, 90, True, 'F1', '1 A 63 V slow-blow')
s.w((30, 90), (34, 90)); s.diode(34, 90, 'r', 'D1', 'M7')
s.w((42, 90), (150, 90)); [s.dot(x, 90) for x in (50, 62, 72, 84)]
s.label(130, 92.5, 'VBAT_P')
s.w(j1[1], (20, 85), (20, 62)); s.gnd(20, 62)
s.diode(50, 74, 'u', 'D2', 'SMAJ64A', kind='tvs'); s.w((50, 82), (50, 90)); s.w((50, 74), (50, 68)); s.gnd(50, 68)
s.cap(62, 90, 'C1', '2.2uF 100V'); s.w((62, 82), (62, 68)); s.gnd(62, 68)
s.cap(72, 90, 'C1B', '2.2uF 100V'); s.w((72, 82), (72, 68)); s.gnd(72, 68)
u2 = s.box(80, 68, 12, 12, 'U2', 'MP9486A', pins_t=[('VIN', 3)], pins_b=[('GND', '8,EP')], pins_r=[('SW', 5)])
s.w(u2['VIN'], (u2['VIN'][0], 90)); s.gnd(*u2['GND'])
s.w(u2['SW'], (96, 74)); s.res(96, 74, True, 'L1', '33uH'); s.w((106, 74), (110, 74)); s.dot(108, 74); s.cap(108, 74, 'C2+C12', '4.7uF+100uF'); s.gnd(108, 66)
s.label(108, 76.5, '+5R')
s.w((110, 74), (114, 74)); s.diode(114, 74, 'r', 'D3', 'SS14'); s.w((122, 74), (150, 74)); s.dot(130, 74); s.dot(140, 74)
s.cap(130, 74, 'C5', '22uF'); s.gnd(130, 66)
s.label(150, 74, '+5V')
j5 = s.term(108, 54, 'J5', ['USB-C VBUS', 'GND'])
s.w(j5[0], (114, 54)); s.diode(114, 54, 'r', 'D5', 'SS14'); s.w((122, 54), (140, 54), (140, 74))
s.w(j5[1], (114, 49), (114, 45)); s.gnd(114, 45)
s.label(36, 44, '+5V', side='l'); s.w((36, 44), (40, 44)); s.dot(40, 44); s.cap(40, 44, 'C6', '10uF'); s.gnd(40, 36)
u3 = s.box(48, 36, 18, 12, 'U3', 'AP2114H-3.3', pins_l=[('VIN', 3)], pins_r=[('VOUT', '2,4')], pins_b=[('GND', 1)])
s.w((40, 44), (44, 44), u3['VIN']); s.gnd(*u3['GND'])
s.w(u3['VOUT'], (82, u3['VOUT'][1])); [s.dot(x, u3['VOUT'][1]) for x in (74, 82)]
s.cap(74, u3['VOUT'][1], 'C7', '22uF'); s.gnd(74, u3['VOUT'][1] - 8)
s.label(82, u3['VOUT'][1], '+3V3 (C9, C17 22uF, C10 100nF at U1; D8 red LED + R14 1k = on-board power light; TP2)')
s.w((150, 90), (156, 90), (156, 60)); s.res(156, 60, False, 'R1', '150k 1206'); s.dot(156, 50)
s.res(156, 50, False, 'R2', '6.8k'); s.gnd(156, 40)
s.w((156, 50), (163, 50)); s.dot(163, 50); s.cap(163, 50, 'C4', '100nF'); s.gnd(163, 42)
s.w((156, 50), (148, 50)); s.pico_stub(148, 50, f'ADC_VBAT -> GPIO{M["VBAT"]}', side='l')
s.label(20, 24, 'J13-2 (PWR LED cathode)', side='l'); s.w((20, 24), (22, 24)); s.res(22, 24, True, 'R11', '1k')
s.w((32, 24), (36, 24)); s.gnd(36, 24)
s.t(40, 24, 'J13-1 = +5V to all three lid LED anodes', ha='left', fs=7.5)
s.note(60, 28, 'Notes:\n'
       '- J1 to the battery bus through an external 2 A inline fuse. D2 clamps surges at 64 V; U2 is rated 100 V.\n'
       '- Buck U2 (MP9486AGN): D7 SS110 from GND to SW, C3 100nF BST-SW, R24 240k / R25 10k set 5.0 V (FB = 0.2 V),\n'
       '  C16 100nF across R24 = feed-forward (needed with the tantalum C12, else it loses regulation above ~30 V in),\n'
       '  EN and DIM (pins 7, 6) tied together and left open = enabled. U2B is an unpopulated R-78HB footprint (fallback).\n'
       '- D3 and D5 OR the regulator and USB-C 5 V, so USB alone can power and program the board.\n'
       '- Battery sense: Vadc = Vbat x 6.8/156.8 (60 V -> 2.6 V), ADC1 so it works with Wi-Fi on.')
pages.append(s)

# ---------------- Sheet 2: inputs
s = Sheet('Sheet 2 - Inputs: inverter dry contact, isolated AC generator sense (mains)')
j2 = s.term(14, 92, 'J2', ['DRY (SP6548 C)', 'DRY (SP6548 NO)'])
s.label(30, 100, '+5V', side='l'); s.w((30, 100), (32, 100)); s.res(32, 100, True, 'R3', '470')
s.w((42, 100), (46, 100), (46, 92), j2[0])
u4 = s.box(66, 76, 24, 18, 'U4', 'PC817S', pins_l=[('A', 1), ('K', 2)], pins_r=[('C', 4), ('E', 3)])
s.w(j2[1], (40, 87), (54, 87)); s.w((54, 87), (54, 89), u4['A']); s.dot(54, 87)
s.diode(54, 79, 'u', 'D4', '1N4148W')
s.w(u4['K'], (54, 81), (54, 79)); s.w((54, 79), (54, 72)); s.gnd(54, 72); s.dot(54, 79)
s.w(u4['E'], (100, 81), (100, 72)); s.gnd(100, 72)
s.w(u4['C'], (112, 89)); s.dot(106, 89); s.dot(112, 89)
s.label(106, 102, '+3V3', side='l'); s.w((106, 102), (106, 99)); s.res(106, 99, False, 'R4', '10k')
s.cap(112, 89, 'C8', '100nF'); s.gnd(112, 81)
s.w((112, 89), (122, 89)); s.pico_stub(122, 89, f'IN_DRY -> GPIO{M["DRY"]}  low = closed')
s.ax.add_patch(Rectangle((2, 30), 96, 37, fill=False, ls='--', ec='#c0392b', lw=1.5))
s.t(4, 64.5, 'MAINS ZONE  120/240 VAC  -  >= 5 mm to all other copper, milled slot under U5', ha='left', fs=8, color='#c0392b', fontweight='bold')
j14 = s.term(14, 56, 'J14', ['AC L', 'AC N'])
s.w(j14[0], (18, 56)); s.res(18, 56, True, 'R20', '33k 2512'); s.res(28, 56, True, 'R21', '33k 2512')
s.w(j14[1], (18, 51), (18, 44)); s.res(18, 44, True, 'R22', '33k 2512'); s.res(28, 44, True, 'R23', '33k 2512')
u5 = s.box(66, 36, 24, 22, 'U5', 'LTV-814S (AC in)', pins_l=[('AC1', 1), ('AC2', 2)], pins_r=[('C', 4), ('E', 3)])
s.w((38, 56), (52, 56), (52, u5['AC1'][1]), u5['AC1']); s.w((38, 44), (52, 44), (52, u5['AC2'][1]), u5['AC2'])
s.w(u5['E'], (100, u5['E'][1]), (100, 32)); s.gnd(100, 32)
s.w(u5['C'], (112, u5['C'][1])); s.dot(106, u5['C'][1])
s.label(106, 60, '+3V3', side='l'); s.w((106, 60), (106, 57)); s.w((106, 47), (106, u5['C'][1])); s.res(106, 57, False, 'R6', '22k')
s.pico_stub(112, u5['C'][1], f'IN_AC -> GPIO{M["AC"]}: 120 Hz pulses = generator AC present')
pages.append(s)

# ---------------- Sheet 3: ESP32 module + USB
s = Sheet('Sheet 3 - ESP32-S3-WROOM-1-N16R8 module, USB-C programming, RESET and BOOT buttons')
gp = {v: k for k, v in B.GPIO.items()}
gp['36'] = 44; gp['37'] = 43
left = [('GND', 1), ('3V3', 2), ('EN', 3)] + [(f'IO{gp[str(n)]}', n) for n in range(4, 15)]
bottom_right = [(f'IO{gp[str(n)]}', n) for n in range(15, 27)] + [(f'IO{gp[str(n)]}', n) for n in range(27, 40)] + [('GND', '40, EP')]
u1 = s.box(60, 14, 40, 84, 'U1', 'ESP32-S3-WROOM-1-N16R8', pins_l=left, pins_r=bottom_right[:13])
u1b = s.box(108, 14, 10, 84, '', '(U1 cont.)', pins_r=bottom_right[13:])
use = {M['AC']: 'IN_AC', M['SDA']: 'SDA (J8)', M['SCL']: 'SCL (J8)', 19: 'USB D-', 20: 'USB D+', M['VBAT']: 'ADC_VBAT',
       M['CSN']: 'RF CSN (U7-19)', M['MOSI']: 'RF MOSI (U7-17)', M['SCK']: 'RF SCK (U7-18)', M['MISO']: 'RF MISO (U7-16)',
       M['GDO0']: 'RF GDO0 (U7-15)', M['GDO2']: 'RF GDO2 (U7-14)', M['BUZZ']: 'BUZZ', M['DRY']: 'IN_DRY', 0: 'BOOT (SW2)',
       M['LED_RUN']: 'LED RUN', M['LED_FLT']: 'LED FAULT', M['BTN']: 'BTN (J12)', M['ENC_SW']: 'ENC SW', M['ENC_B']: 'ENC B', M['ENC_A']: 'ENC A'}
for lab, (x, y) in list(u1.items()) + list(u1b.items()):
    if lab.startswith('IO') and int(lab[2:]) in use:
        s.pico_stub(x, y, use[int(lab[2:])], side='l' if x < 60 else 'r')
s.gnd(*u1b['GND'])
s.label(u1['3V3'][0], u1['3V3'][1], '+3V3', side='l')
s.gnd(*u1['GND'])
s.label(u1['EN'][0], u1['EN'][1], 'EN: R5 10k to 3V3, C11 1uF to GND, SW1 RESET button to GND', side='l')
j5 = s.box(146, 64, 20, 26, 'J5', 'USB-C (TYPE-C-31-M-12)', pins_l=[('VBUS', 'A4B9'), ('D+', 'A6/B6'), ('D-', 'A7/B7'), ('CC1', 'A5'), ('CC2', 'B5'), ('GND', 'A1B12')])
s.res(152, 58, False, 'R7', '5.1k'); s.res(160, 58, False, 'R8', '5.1k'); s.gnd(152, 48); s.gnd(160, 48)
s.note(140, 40, 'CC1 -> R7 5.1k -> GND, CC2 -> R8 5.1k -> GND\n'
       '(USB-C sink: 5 V default power).\nD+ -> GPIO20, D- -> GPIO19 (native USB:\n'
       'flashing + console, no USB-UART chip).\nU6 SRV05-4: ESD clamp on D+, D-, VBUS.\nSW2 BOOT: hold while tapping SW1 RESET only\n'
       'if the board will not enter download mode.')
pages.append(s)

# ---------------- Sheet 4: buzzer, LEDs, panel, radio header
s = Sheet('Sheet 4 - Buzzer, status LEDs, encoder, BACK button, OLED connector, CC1101 radio module')
s.pico_stub(40, 90, f'GPIO{M["BUZZ"]}', side='l'); s.w((40, 90), (44, 90)); s.res(44, 90, True, 'R10', '1k')
q = s.box(60, 84, 12, 12, 'Q1', 'MMBT3904', pins_l=[('B', 1)], pins_t=[('C', 3)], pins_b=[('E', 2)])
s.w((54, 90), q['B']); s.gnd(*q['E'])
s.w(q['C'], (66, 100), (90, 100)); s.dot(80, 100)
s.diode(80, 96, 'u', 'D6', '1N4148W'); s.w((80, 96), (80, 100))
s.t(100, 98, 'BZ1 5 V buzzer between +5V and Q1 collector', ha='left', fs=7.5)
for k, (g, r, d, nm) in enumerate(((M['LED_RUN'], 'R26', 'Q2', 'RUN (green)'), (M['LED_FLT'], 'R27', 'Q3', 'FAULT (red)'))):
    y = 70 - k * 10
    s.pico_stub(40, y, f'GPIO{g}', side='l'); s.w((40, y), (44, y)); s.res(44, y, True, r, '10k')
    s.w((54, y), (58, y)); s.label(58, y, f'base of {d} (MMBT3904, emitter GND); collector -> R1{k + 2} 1k -> J13-{k + 3} = {nm} LED cathode')
rows = [('J9 ENCODER (XH-5)', f'1 A=GPIO{M["ENC_A"]} | 2 B=GPIO{M["ENC_B"]} | 3 SW=GPIO{M["ENC_SW"]} | 4 +3V3 | 5 GND   [R17-R19 10k pull-ups, C13-C15 10nF to GND]'),
        ('J12 BACK (XH-2)', f'1 BTN=GPIO{M["BTN"]} | 2 GND (internal pull-up)'),
        ('J13 LEDS (XH-4)', '1 +5V (all LED anodes) | 2 PWR cathode (R11 1k to GND) | 3 RUN cathode (R12 1k, Q2) | 4 FAULT cathode (R13 1k, Q3)'),
        ('J8 OLED (XH-4)', f'GND | 3V3 | SCL=GPIO{M["SCL"]} | SDA=GPIO{M["SDA"]}   [R16, R15 4.7k pull-ups]'),
        ('U7 E07-400M10S radio', f'on board, antenna on its IPEX socket (pin 21 ANT unused) | 9 VCC=3V3 | 1-5,11,12,20,22 GND | GDO0=GPIO{M["GDO0"]} | CSN=GPIO{M["CSN"]} | SCK=GPIO{M["SCK"]} | SI/MOSI=GPIO{M["MOSI"]} | SO/MISO=GPIO{M["MISO"]} | GDO2=GPIO{M["GDO2"]}'),
        ('Not used', 'GPIO3, 45, 46 (strapping), 35-37 (octal PSRAM), 7, 15-18, 1, 43/44 (console)')]
for k, (a, b) in enumerate(rows):
    s.t(4, 40 - k * 5, a, ha='left', fs=8, fontweight='bold'); s.t(50, 40 - k * 5, b, ha='left', fs=7.5)
pages.append(s)

items = sorted(B.NETS.items(), key=lambda kv: (kv[0] != 'GND', kv[0]))
lines = []
for n, pl in items:
    txt = ', '.join(pl)
    while len(txt) > 150:
        cut = txt[:150].rfind(',')
        lines.append((n, txt[:cut + 1])); txt = txt[cut + 2:]; n = ''
    lines.append((n, txt))
per = 52
for pg in range(0, len(lines), per):
    s = Sheet(f'Netlist (authoritative - generated from the PCB source) {pg // per + 1}')
    for k, (n, txt) in enumerate(lines[pg:pg + per]):
        y = 100 - k * 1.9
        s.t(3, y, n, ha='left', fs=7, fontweight='bold', family='monospace')
        s.t(24, y, txt, ha='left', fs=6.6, family='monospace')
    pages.append(s)
import os
os.makedirs('../docs', exist_ok=True)
with PdfPages('../docs/GenAutoStart_RevA_schematic.pdf') as pdf:
    for p in pages:
        pdf.savefig(p.fig)
for i, p in enumerate(pages[:4]):
    p.fig.savefig(f'/tmp/sch_{i+1}.png', dpi=60)
print('pages', len(pages))
