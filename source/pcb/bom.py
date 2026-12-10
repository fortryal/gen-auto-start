"""Full bill of materials for PCB Rev A: board parts (who fits them) + off-board items."""
import csv, re
import board as B

def natkey(r):
    m = re.match(r'([A-Z]+)(\d+)([A-Z]*)', r)
    return (m.group(1), int(m.group(2)), m.group(3)) if m else (r, 0, '')

groups = {}
for ref, c in B.C.items():
    if c['asm'] == 'none':
        continue
    groups.setdefault((c['val'], c['fp'], c['mpn'], c['lcsc'], c['asm']), []).append(ref)
rows = []
for (val, fp, mpn, lcsc, asm), refs in sorted(groups.items(), key=lambda kv: ({'smt': 0, 'tht': 1}.get(kv[0][4], 2), natkey(sorted(kv[1], key=natkey)[0]))):
    refs = sorted(refs, key=natkey)
    rows.append([', '.join(refs), len(refs), val, fp, mpn, lcsc, 'JLCPCB' if asm == 'smt' else ('JLCPCB (through-hole)' if asm == 'tht' else 'You (hand solder)')])
off = [
    ('(OLED)', 1, '1.3" OLED 128x64 SH1106, I2C, 4-pin (GND VCC SCL SDA), 35.4 x 33.5 mm', 'module', 'generic', '', 'Lid: behind the window, pins toward the bottom; 4x M3x6 self-tapping through its corner holes into the lid bosses'),
    ('(ENC)', 1, 'EC11 rotary encoder with push switch, panel mount (M7 threaded bushing + nut), 6 mm D-shaft ~20 mm', 'panel', 'generic EC11 with M7 bushing', '', 'Lid: 7.2 mm hole, nut on top'),
    ('(KNOB)', 1, 'Knob for 6 mm D-shaft', '', 'generic', '', 'Lid'),
    ('(BTN)', 1, '12 mm panel-mount momentary push button, normally open', 'panel', 'generic', '', 'Lid: 12.2 mm hole, nut underneath'),
    ('(LED)', 3, '5 mm LEDs: 2 green (PWR, RUN), 1 red (FAULT) + 3 plastic 5 mm LED panel holders (6 mm hole)', 'panel', 'generic', '', 'Lid: 6.2 mm holes'),
    ('(PIG)', 1, 'IPEX (U.FL / IPEX-1) to SMA-female bulkhead pigtail, 15 cm, 1.13 mm cable', '', 'generic', '', 'Radio module U7 to the gland plate'),
    ('(ANT)', 1, '433 MHz SMA antenna', '', 'generic', '', 'Gland plate, between BATT and DRY'),
    ('(LEADS)', 4, 'JST XH 2.5 mm pre-wired plugs, 10 cm, single-ended: one each 2-, 4-, 4- and 5-pin', '', 'generic "JST XH pre-crimped cable"', '', 'Plug at the board, wires soldered to the lid parts'),
    ('(GLAND)', 3, 'PG7 cable gland (3-6.5 mm cable)', '', 'generic', '', 'Enclosure'),
    ('(HW)', 12, '8x M3x6 self-tapping (4 board + 4 OLED) + 4x M3x10 self-tapping (lid) - no inserts', '', 'generic', '', 'Enclosure'),
    ('(FUSE)', 2, 'Inline 5x20 mm fuse holder with 2 A ceramic time-delay fuse Littelfuse 0477002.MXP (one battery + one AC sense)', '', 'generic', '', 'At the tap points'),
]
import os
os.makedirs('../docs', exist_ok=True)
with open('../docs/GenAutoStart_RevA_BOM.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['References', 'Qty', 'Value / description', 'Footprint', 'Manufacturer part', 'LCSC', 'Fitted by'])
    w.writerows(rows)
    w.writerows([list(r) for r in off])
print(len(rows), 'board lines,', sum(r[1] for r in rows), 'board parts;', len(off), 'off-board lines')
