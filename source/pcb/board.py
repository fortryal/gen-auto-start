"""Gen Auto-Start PCB Rev A: compact SMD design for JLCPCB assembly.
Units mm, origin bottom-left, y up, rotation CCW degrees.
Pads: (name, x, y, shape 'R'|'C'|'O', w, h, drill, layers)  drill None = SMD; drill (dw, dh) = plated hole/slot.
"""
import math

BOARD_W = 86.4
BOARD_H = 64.2
TOP, BOTH = ('T',), ('T', 'B')


def P(name, x, y, sh, w, h, drill=None, layers=None, paste=True):
    return dict(name=name, x=x, y=y, sh=sh, w=w, h=h, drill=drill,
                layers=layers or (BOTH if drill else TOP), paste=paste and drill is None)


# ---------------------------------------------------------------- SMD footprints (IPC-nominal land patterns)
def two_term(pitch, pw, ph, n1='1', n2='2', body=None):
    """two pads along x at +-pitch/2."""
    bx, by = body or (pitch + pw * 0.6, ph)
    return dict(pads=[P(n1, -pitch / 2, 0, 'R', pw, ph), P(n2, pitch / 2, 0, 'R', pw, ph)],
                body=[('rect', -bx / 2, -by / 2, bx / 2, by / 2)],
                court=(-pitch / 2 - pw / 2 - 0.2, -max(ph, by) / 2 - 0.2, pitch / 2 + pw / 2 + 0.2, max(ph, by) / 2 + 0.2))


def fp_diode(pitch, pw, ph, bx, by):
    f = two_term(pitch, pw, ph, 'K', 'A', (bx, by))
    f['body'].append(('rect', -bx / 2, -by / 2, -bx / 2 + 0.5, by / 2))   # cathode band
    return f


def fp_led0805():
    f = two_term(2.0, 1.2, 1.4, 'K', 'A', (2.0, 1.25))
    f['body'].append(('line', -1.9, -0.9, -1.9, 0.9))
    return f


def fp_sot23():
    pads = [P('1', -0.95, -1.05, 'R', 0.6, 1.1), P('2', 0.95, -1.05, 'R', 0.6, 1.1), P('3', 0, 1.05, 'R', 0.6, 1.1)]
    return dict(pads=pads, body=[('rect', -1.45, -0.65, 1.45, 0.65)], court=(-1.7, -1.8, 1.7, 1.8))


def fp_sot223():
    pads = [P('1', -2.3, -3.15, 'R', 1.0, 1.8), P('2', 0, -3.15, 'R', 1.0, 1.8), P('3', 2.3, -3.15, 'R', 1.0, 1.8),
            P('4', 0, 3.15, 'R', 3.6, 1.8)]
    return dict(pads=pads, body=[('rect', -3.3, -1.8, 3.3, 1.8)], court=(-3.6, -4.3, 3.6, 4.3))


def fp_sot236():
    """SOT-23-6. Pin 1 top-left, 1-3 down the left side, 4-6 up the right side."""
    pads = [P(str(i + 1), -1.2, 0.95 - i * 0.95, 'R', 1.2, 0.6) for i in range(3)]
    pads += [P(str(4 + i), 1.2, -0.95 + i * 0.95, 'R', 1.2, 0.6) for i in range(3)]
    return dict(pads=pads, body=[('rect', -0.8, -1.45, 0.8, 1.45), ('circ', -0.35, 1.0, 0.2)], court=(-2.0, -1.7, 2.0, 1.7))


def fp_soic8ep():
    """SOIC-8 with exposed pad (MP9486AGN). Pin 1 top-left; EP = GND with 4 thermal vias."""
    pads = [P(str(i + 1), -2.7, 1.905 - i * 1.27, 'R', 1.55, 0.6) for i in range(4)]
    pads += [P(str(5 + i), 2.7, -1.905 + i * 1.27, 'R', 1.55, 0.6) for i in range(4)]
    pads.append(P('EP', 0, 0, 'R', 2.3, 3.1, paste=False))
    return dict(pads=pads, body=[('rect', -1.95, -2.45, 1.95, 2.45), ('circ', -1.3, 1.8, 0.25)], court=(-3.7, -2.7, 3.7, 2.7),
                paste_extra=[(0, dy, 1.6, 1.0) for dy in (-0.8, 0.8)],
                fvias=[('EP', dx, dy) for dx in (-0.55, 0.55) for dy in (-0.9, 0.9)])


def fp_ind6045():
    """6 x 6 mm shielded power inductor (SWPA6045 class)."""
    f = two_term(4.6, 2.2, 6.0, body=(6.0, 6.0))
    return f


def fp_tact5():
    """5.1 x 5.1 mm SMD tact switch (TS-1187A). Only two diagonal pads carry nets, so either internal pairing works."""
    pads = [P('1', -3.2, 1.85, 'R', 1.4, 0.9), P('2', 3.2, 1.85, 'R', 1.4, 0.9),
            P('3', -3.2, -1.85, 'R', 1.4, 0.9), P('4', 3.2, -1.85, 'R', 1.4, 0.9)]
    return dict(pads=pads, body=[('rect', -2.55, -2.55, 2.55, 2.55), ('circ', 0, 0, 1.3)], court=(-4.1, -2.7, 4.1, 2.7))


def fp_tp():
    return dict(pads=[P('1', 0, 0, 'C', 1.5, 1.5, paste=False)], body=[], court=(-1.0, -1.0, 1.0, 1.0))


def fp_e07():
    """Ebyte E07-400M10S (CC1101, 14 x 20 mm). Pad pattern measured from the LCSC/EasyEDA model of C2965513:
    each long side has 3 pins at the IPEX-socket end, a 220 mil gap, then 8 pins, all at 50 mil pitch.
    Pins 1-11 run along one side and 12-22 back along the other (counter-clockwise from the top);
    pins 20-22 (GND, ANT, GND) sit next to the IPEX socket. Origin = centre of the pad pattern (JLCPCB's origin)."""
    off = [-8.509, -7.239, -5.969, -0.381, 0.889, 2.159, 3.429, 4.699, 5.969, 7.239, 8.509]
    pads = [P(str(k + 1), 7.15, off[k], 'R', 2.3, 0.8) for k in range(11)]
    pads += [P(str(12 + j), -7.15, off[10 - j], 'R', 2.3, 0.8) for j in range(11)]
    return dict(pads=pads, body=[('rect', -7.0, -9.49, 7.0, 10.51), ('circ', 5.6, -8.5, 0.4), ('rect', -5.55, -8.3, -3.05, -5.7)],
                court=(-8.4, -10.0, 8.4, 11.0))


def fp_smdip4():
    """4-pin DIP optocoupler, 'S' gull-wing lead form (LTV-814S, PC817S). Pin 1 top-left."""
    pads = [P('1', -4.6, 1.27, 'R', 2.0, 1.3), P('2', -4.6, -1.27, 'R', 2.0, 1.3),
            P('3', 4.6, -1.27, 'R', 2.0, 1.3), P('4', 4.6, 1.27, 'R', 2.0, 1.3)]
    return dict(pads=pads, body=[('rect', -3.3, -2.45, 3.3, 2.45), ('circ', -2.4, 1.6, 0.35)], court=(-5.8, -2.7, 5.8, 2.7))


def fp_wroom():
    """ESP32-S3-WROOM-1 land pattern (pads per Espressif/LCSC footprint, as published for C2913202).
    Antenna end = +y. Module body 18 x 25.5 mm, from y=-9.5 to +16.0; antenna area y > ~+10 overhangs the board."""
    pads = []
    for i in range(14):                     # pins 1..14 left column, top to bottom
        pads.append(P(str(i + 1), -8.75, 9.045 - i * 1.27, 'R', 1.5, 0.9))
    for i in range(12):                     # pins 15..26 bottom row, left to right
        pads.append(P(str(15 + i), -6.985 + i * 1.27, -8.745, 'R', 0.9, 1.5))
    for i in range(14):                     # pins 27..40 right column, bottom to top
        pads.append(P(str(27 + i), 8.75, -7.465 + i * 1.27, 'R', 1.5, 0.9))
    ep = P('EP', -1.5, 1.325, 'R', 3.9, 3.9, paste=False)
    pads.append(ep)
    paste = [(-1.5 + dx, 1.325 + dy) for dx in (-1.4, 0, 1.4) for dy in (-1.4, 0, 1.4)]
    fvias = [(-1.5 + dx, 1.325 + dy) for dx in (-0.7, 0.7) for dy in (-0.7, 0.7)]
    return dict(pads=pads, body=[('rect', -9.0, -9.5, 9.0, 16.0), ('line', -9.0, 10.0, 9.0, 10.0)],
                court=(-9.6, -9.6, 9.6, 10.2), paste_extra=[(x, y, 0.9, 0.9) for x, y in paste],
                fvias=[('EP', x, y) for x, y in fvias])


def fp_usbc():
    """HRO TYPE-C-31-M-12 (LCSC C165948), pads per published footprint. Mouth toward -y (rotate 180 for a top-edge port).
    Fixed fan-out: D+ pads joined under the body and taken down to a via; D- pads joined above the pad row;
    CC1/CC2 escape straight out. Router picks these up at virtual end pads."""
    pads = []
    for nm, x in (('B8', -1.75), ('A5', -1.25), ('B7', -0.75), ('A6', -0.25), ('A7', 0.25), ('B6', 0.75), ('A8', 1.25), ('B5', 1.75)):
        pads.append(P(nm, x, 2.174, 'R', 0.3, 1.3))
    for nm, x in (('G1', -3.2), ('V1', -2.4), ('V2', 2.4), ('G2', 3.2)):
        pads.append(P(nm, x, 2.174, 'R', 0.6, 1.3))
    for nm, x, y, hh, oh in (('S1', -4.325, -2.774, 1.4, 1.8), ('S2', 4.325, -2.774, 1.4, 1.8),
                             ('S3', -4.325, 1.406, 1.6, 2.0), ('S4', 4.325, 1.406, 1.6, 2.0)):
        pads.append(P(nm, x, y, 'O', 1.2, oh, drill=(0.8, hh)))
    stubs = [   # (pad whose net it carries, layer, points, width)
        ('A7', 'T', [(0.25, 2.7), (0.25, 3.55), (-0.75, 3.55), (-0.75, 2.7)], 0.2),
        ('A7', 'T', [(-0.25, 3.55), (-0.25, 4.6)], 0.2),
        ('A6', 'T', [(-0.25, 1.65), (-0.25, 0.9), (0.75, 0.9), (0.75, 1.65)], 0.2),
        ('A6', 'T', [(0.25, 0.9), (0.25, 0.35)], 0.2),
        ('A5', 'T', [(-1.25, 2.7), (-1.25, 3.3), (-1.6, 3.65), (-1.6, 4.4)], 0.2),
        ('B5', 'T', [(1.75, 2.7), (1.75, 4.4)], 0.2),
        ('G1', 'T', [(-3.2, 2.0), (-4.325, 2.0)], 0.4),
        ('G2', 'T', [(3.2, 2.0), (4.325, 2.0)], 0.4),
    ]
    fvias = [('A6', 0.25, 0.35)]
    terms = [('A7', -0.25, 4.6, TOP), ('A6', 0.25, 0.35, ('B',)), ('A5', -1.6, 4.4, TOP), ('B5', 1.75, 4.4, TOP)]
    npth = [(-2.9, 0.906, 0.75), (2.9, 0.906, 0.75)]
    return dict(pads=pads, body=[('rect', -4.47, -4.5, 4.47, 2.85)], court=(-5.1, -4.6, 5.1, 3.1),
                stubs=stubs, fvias=fvias, terms=terms, npth=npth)


# ---------------------------------------------------------------- through-hole footprints (hand-soldered)
def fp_term2():
    pads = [P('1', 0, 0, 'R', 2.5, 2.5, (1.3, 1.3)), P('2', 5.08, 0, 'C', 2.5, 2.5, (1.3, 1.3))]
    return dict(pads=pads, body=[('rect', -2.54, -4.0, 7.62, 4.4), ('line', -2.54, -2.6, 7.62, -2.6)],
                court=(-2.6, -4.1, 7.7, 4.5))


def fp_sip3():
    pads = [P(str(i + 1), (i - 1) * 2.54, 0, 'R' if i == 0 else 'C', 1.8, 1.8, (1.0, 1.0)) for i in range(3)]
    return dict(pads=pads, body=[('rect', -5.9, -2.2, 5.9, 6.4)], court=(-6.0, -2.3, 6.0, 6.5))


def fp_buz12():
    pads = [P('+', 0, 0, 'R', 1.8, 1.8, (0.9, 0.9)), P('-', 7.62, 0, 'C', 1.8, 1.8, (0.9, 0.9))]
    return dict(pads=pads, body=[('circ', 3.81, 0, 6.1), ('line', -0.9, 2.2, 0.9, 2.2), ('line', 0, 1.3, 0, 3.1)],
                court=(3.81 - 6.2, -6.2, 3.81 + 6.2, 6.2))


def fp_hdr(n, sq=True):
    pads = [P(str(i + 1), i * 2.54, 0, 'R' if (i == 0 and sq) else 'C', 1.7, 1.7, (1.0, 1.0)) for i in range(n)]
    return dict(pads=pads, body=[('rect', -1.27, -1.27, (n - 1) * 2.54 + 1.27, 1.27)],
                court=(-1.3, -1.3, (n - 1) * 2.54 + 1.3, 1.3))


def fp_xh(n):
    """JST XH vertical shrouded header (B{n}B-XH-A), 2.5 mm pitch: locking, keyed plug. Pin 1 square."""
    w = (n - 1) * 2.5
    pads = [P(str(i + 1), i * 2.5, 0, 'R' if i == 0 else 'C', 1.7, 1.7, (1.0, 1.0)) for i in range(n)]
    return dict(pads=pads, body=[('rect', -2.45, -2.35, w + 2.45, 3.4)],
                court=(-2.5, -2.4, w + 2.5, 3.45))


def fp_ec11():
    """Alps EC11 vertical rotary encoder with push switch. Shaft at origin. A-C-B pins at y=-7.5, switch at y=+7.0,
    mounting tabs at x=+-5.7 (slots). Verify against your encoder's datasheet before ordering."""
    pads = [P('A', -2.5, -7.5, 'R', 1.8, 1.8, (1.0, 1.0)), P('C', 0, -7.5, 'C', 1.8, 1.8, (1.0, 1.0)),
            P('B', 2.5, -7.5, 'C', 1.8, 1.8, (1.0, 1.0)),
            P('S1', -2.5, 7.0, 'C', 1.8, 1.8, (1.0, 1.0)), P('S2', 2.5, 7.0, 'C', 1.8, 1.8, (1.0, 1.0)),
            P('M1', -5.7, 0, 'O', 2.4, 3.4, (1.5, 2.6)), P('M2', 5.7, 0, 'O', 2.4, 3.4, (1.5, 2.6))]
    return dict(pads=pads, body=[('rect', -6.2, -6.7, 6.2, 6.7), ('circ', 0, 0, 3.0)], court=(-7.0, -8.6, 7.0, 8.1))


def fp_tact12():
    """12 x 12 mm through-hole tactile switch; 1/1b and 2/2b are joined inside."""
    pads = [P('1', -6.25, 2.5, 'R', 2.0, 2.0, (1.1, 1.1)), P('1b', 6.25, 2.5, 'C', 2.0, 2.0, (1.1, 1.1)),
            P('2', -6.25, -2.5, 'C', 2.0, 2.0, (1.1, 1.1)), P('2b', 6.25, -2.5, 'C', 2.0, 2.0, (1.1, 1.1))]
    return dict(pads=pads, body=[('rect', -6.0, -6.0, 6.0, 6.0), ('circ', 0, 0, 3.5)], court=(-7.4, -6.2, 7.4, 6.2))


FOOTPRINTS = {
    'R0603': two_term(1.6, 0.9, 1.0, body=(1.6, 0.8)),
    'C0603': two_term(1.6, 0.9, 1.0, body=(1.6, 0.8)),
    'R0805': two_term(2.0, 1.2, 1.4, body=(2.0, 1.25)),
    'C0805': two_term(2.0, 1.2, 1.4, body=(2.0, 1.25)),
    'R1206': two_term(3.0, 1.2, 1.8, body=(3.2, 1.6)),
    'F1206': two_term(3.0, 1.2, 1.8, body=(3.2, 1.6)),
    'C1210': two_term(3.0, 1.2, 2.7, body=(3.2, 2.5)),
    'R2512': two_term(6.1, 1.5, 3.4, body=(6.3, 3.2)),
    'SOD123': fp_diode(3.3, 0.9, 1.2, 2.7, 1.6),
    'SMA': fp_diode(4.2, 1.8, 2.2, 4.3, 2.6),
    'LED0805': fp_led0805(),
    'SOT23': fp_sot23(),
    'SOT223': fp_sot223(),
    'SMDIP4': fp_smdip4(),
    'WROOM1': fp_wroom(),
    'USBC': fp_usbc(),
    'TERM2': fp_term2(),
    'SIP3': fp_sip3(),
    'BUZ12': fp_buz12(),
    'HDR2': fp_hdr(2), 'HDR4': fp_hdr(4), 'HDR8': fp_hdr(8),
    'XH2': fp_xh(2), 'XH4': fp_xh(4), 'XH5': fp_xh(5), 'XH8': fp_xh(8),
    'EC11': fp_ec11(),
    'SOT236': fp_sot236(), 'SOIC8EP': fp_soic8ep(), 'IND6045': fp_ind6045(), 'TACT5': fp_tact5(), 'TP': fp_tp(),
    'E07': fp_e07(), 'TANT6032': two_term(5.0, 2.2, 2.4, body=(6.0, 3.2)),
    'TACT12': fp_tact12(),
}

# ---------------------------------------------------------------- components
# assembly: 'smt' = JLCPCB places it; 'hand' = you solder it
C = {}
def add(ref, fp, val, x, y, rot=0, mpn='', lcsc='', asm='smt'):
    C[ref] = dict(fp=fp, val=val, x=x, y=y, rot=rot, mpn=mpn, lcsc=lcsc, asm=asm)

# ---- mains zone (bottom-left): AC sense, isolated by >= 5 mm and a milled slot under U5
add('J14', 'TERM2', 'AC SENSE L/N', 3.2, 5.0, asm='tht', mpn='Kangnex WJ500V-5.08-2P (250 V)', lcsc='C8465')
add('R20', 'R2512', '33k 1W', 3.6, 14.2, 90, mpn='2512 33k 2W 200V', lcsc='C175474')
add('R21', 'R2512', '33k 1W', 3.6, 23.6, 90, mpn='2512 33k 2W 200V', lcsc='C175474')
add('R22', 'R2512', '33k 1W', 11.0, 14.2, 90, mpn='2512 33k 2W 200V', lcsc='C175474')
add('R23', 'R2512', '33k 1W', 11.0, 23.6, 90, mpn='2512 33k 2W 200V', lcsc='C175474')
add('U5', 'SMDIP4', 'LTV-814S', 19.0, 30.4, 0, mpn='Lite-On LTV-814S-TA1-A', lcsc='C108051')
SLOTS = [(18.4, 27.4, 19.6, 33.4)]       # milled slot under U5 between its input and output pads

# ---- battery input + 5 V
add('J1', 'TERM2', 'BATT 12-60V', 29.0, 5.0, asm='tht', mpn='Kangnex WJ500V-5.08-2P', lcsc='C8465')
add('F1', 'F1206', '1A 63V T', 31.6, 12.4, 90, mpn='Littelfuse 0468001.NRHF 1A 63V slow-blow (rides through hot-plug inrush)', lcsc='C45157')
add('D1', 'SMA', 'M7', 36.0, 11.4, 0, mpn='M7 (1N4007 SMA)', lcsc='C95872')
add('D2', 'SMA', 'SMAJ64A', 36.0, 16.0, 180, mpn='Littelfuse SMAJ64A', lcsc='C315988')
add('C1', 'C1210', '2.2uF 100V', 41.6, 13.0, 90, mpn='PSA FS32X225K101EGG 1210 2.2uF 100V X7R', lcsc='C153036')
add('C1B', 'C1210', '2.2uF 100V', 45.0, 13.0, 90, mpn='PSA FS32X225K101EGG 1210 2.2uF 100V X7R', lcsc='C153036')
add('U2', 'SOIC8EP', 'MP9486A', 55.0, 6.6, 0, mpn='MPS MP9486AGN-Z (100 V 1 A buck)', lcsc='C404013')
add('U2B', 'SIP3', 'R-78HB fallback', 44.5, 3.2, 0, asm='none', mpn='not fitted: RECOM R-78HB5.0-0.5 fits here if the buck is ever bypassed')
add('L1', 'IND6045', '33uH 1.4A', 62.6, 7.6, 0, mpn='CENKER CKCS6045-33uH/M (Isat 1.45 A, 6x6 mm)', lcsc='C354635')
add('D7', 'SMA', 'SS110', 56.2, 2.1, 180, mpn='SS110 (1 A 100 V Schottky, SMA)', lcsc='C18199178')
add('C3', 'C0603', '100nF', 51.4, 2.3, 90, mpn='0603 100nF 50V X7R', lcsc='C14663')
add('R24', 'R0603', '240k', 55.4, 11.4, 0, mpn='0603 240k 1%', lcsc='C4197')
add('R25', 'R0603', '10k', 52.0, 11.4, 0, mpn='0603 10k 1%', lcsc='C25804')
add('C16', 'C0603', '100nF', 55.4, 13.1, 0, mpn='0603 100nF 50V X7R (feed-forward across R24 - MP9486A needs it with a tantalum output cap)', lcsc='C14663')
add('C12', 'TANT6032', '100uF 10V', 62.6, 13.4, 180, mpn='Kyocera AVX TAJC107K010RNJ 100uF 10V tantalum case C 6032', lcsc='C8649')
add('C2', 'C0805', '4.7uF', 62.6, 17.0, 0, mpn='0805 4.7uF >=10V X5R/X7R', lcsc='C1779')
add('D3', 'SMA', 'SS14', 52.0, 17.0, 180, mpn='SS14', lcsc='C2480')
add('C5', 'C0805', '22uF 10V', 45.8, 19.6, 0, mpn='0805 22uF 10V X5R', lcsc='C45783')
add('R1', 'R1206', '150k', 59.4, 18.0, 90, mpn='1206 150k 5% (Vbat cal trims the reading)', lcsc='C2907431')
add('R2', 'R0603', '6.8k', 59.4, 22.6, 90, mpn='0603 6.8k 1%', lcsc='C23212')
add('C4', 'C0603', '100nF', 57.4, 22.6, 90, mpn='0603 100nF 50V X7R', lcsc='C14663')
add('R11', 'R0603', '1k', 81.6, 22.6, 0, mpn='0603 1k 1%', lcsc='C21190')

# ---- 3.3 V regulator
add('U3', 'SOT223', 'AP2114H-3.3', 37.6, 25.6, 0, mpn='Diodes AP2114H-3.3TRG1 (1 A LDO, 0.45 V dropout)', lcsc='C150716')
add('C6', 'C0805', '10uF 25V', 32.0, 25.6, 90, mpn='0805 10uF 25V X5R', lcsc='C15850')
add('C7', 'C0805', '22uF 10V', 33.0, 31.4, 0, mpn='0805 22uF 10V X5R', lcsc='C45783')

# ---- USB-C (top edge, under the OLED module) for power and programming
add('J5', 'USBC', 'USB-C', 3.9, 45.88, 270, mpn='HRO TYPE-C-31-M-12', lcsc='C165948')
add('U6', 'SOT236', 'SRV05-4', 12.4, 46.0, 0, mpn='SRV05-4-P-T7 (USB ESD protection)', lcsc='C85364')
add('D5', 'SMA', 'SS14', 17.5, 40.6, 180, mpn='SS14', lcsc='C2480')
add('R7', 'R0603', '5.1k', 10.8, 51.6, 0, mpn='0603 5.1k 1%', lcsc='C23186')
add('R8', 'R0603', '5.1k', 10.8, 40.4, 0, mpn='0603 5.1k 1%', lcsc='C23186')

# ---- ESP32-S3 module (antenna overhangs the top edge)
add('U1', 'WROOM1', 'ESP32-S3-WROOM-1-N16R8', 50.0, 53.8, 0, mpn='ESP32-S3-WROOM-1-N16R8', lcsc='C2913202')
add('C9', 'C0805', '22uF 10V', 37.4, 60.6, 90, mpn='0805 22uF 10V X5R', lcsc='C45783')
add('C17', 'C0805', '22uF 10V', 35.2, 60.6, 90, mpn='0805 22uF 10V X5R', lcsc='C45783')
add('D8', 'LED0805', 'red LED', 30.0, 61.4, 0, mpn='0805 red LED (on-board power light)', lcsc='C84256')
add('R14', 'R0603', '1k', 30.0, 58.6, 0, mpn='0603 1k 1%', lcsc='C21190')
add('C10', 'C0603', '100nF', 39.0, 56.6, 90, mpn='0603 100nF 50V X7R', lcsc='C14663')
add('R5', 'R0603', '10k', 37.6, 51.8, 90, mpn='0603 10k', lcsc='C25804')
add('C11', 'C0603', '1uF', 39.2, 51.8, 90, mpn='0603 1uF 25V X7R', lcsc='C15849')
add('SW1', 'TACT5', 'RESET', 33.0, 47.0, 0, mpn='XKB TS-1187A-B-A-B tact switch', lcsc='C318884')
add('SW2', 'TACT5', 'BOOT', 65.5, 39.5, 0, mpn='XKB TS-1187A-B-A-B tact switch', lcsc='C318884')

# ---- dry contact input (bottom right)
add('J2', 'TERM2', 'INV DRY', 69.0, 5.0, asm='tht', mpn='Kangnex WJ500V-5.08-2P', lcsc='C8465')
add('R3', 'R0805', '470', 67.8, 12.6, 90, mpn='0805 470R', lcsc='C17710')
add('D4', 'SOD123', '1N4148W', 71.2, 12.2, 90, mpn='1N4148W', lcsc='C81598')
add('U4', 'SMDIP4', 'PC817S', 78.4, 16.6, 0, mpn='PC817SA', lcsc='C41416269')
add('R4', 'R0603', '10k', 85.2, 22.4, 90, mpn='0603 10k', lcsc='C25804')
add('C8', 'C0603', '100nF', 85.2, 12.6, 90, mpn='0603 100nF 50V X7R', lcsc='C14663')

# ---- buzzer
add('BZ1', 'BUZ12', '5V buzzer', 48.4, 33.8, 0, asm='tht', mpn='TMB12A05 12 mm 5 V active buzzer, 7.6 mm pitch', lcsc='C781860')
add('Q1', 'SOT23', 'MMBT3904', 61.2, 30.6, 0, mpn='MMBT3904', lcsc='C7420353')
add('R10', 'R0603', '1k', 61.2, 35.4, 0, mpn='0603 1k', lcsc='C21190')
add('D6', 'SOD123', '1N4148W', 61.2, 26.2, 0, mpn='1N4148W', lcsc='C81598')

# ---- front panel (all parts are on the lid, wired with JST XH leads): LED resistors, encoder pull-ups
add('J13', 'XH4', 'LEDS', 70.0, 22.0, 0, asm='tht', mpn='JST B4B-XH-A(LF)(SN)', lcsc='C144395')
add('J9', 'XH5', 'ENCODER', 76.0, 32.0, 90, asm='tht', mpn='JST B5B-XH-A(LF)(SN)', lcsc='C157991')
add('J12', 'XH2', 'BACK', 66.5, 30.0, 0, asm='tht', mpn='JST B2B-XH-A(LF)(SN)', lcsc='C158012')
add('R12', 'R0603', '1k', 84.6, 33.7, 90, mpn='0603 1k 1%', lcsc='C21190')
add('Q2', 'SOT23', 'MMBT3904', 81.0, 33.7, 0, mpn='MMBT3904', lcsc='C7420353')
add('R26', 'R0603', '10k', 81.0, 36.8, 0, mpn='0603 10k 1%', lcsc='C25804')
add('R13', 'R0603', '1k', 84.6, 27.4, 90, mpn='0603 1k 1%', lcsc='C21190')
add('Q3', 'SOT23', 'MMBT3904', 81.0, 27.4, 0, mpn='MMBT3904', lcsc='C7420353')
add('R27', 'R0603', '10k', 81.0, 30.5, 0, mpn='0603 10k 1%', lcsc='C25804')
add('R17', 'R0603', '10k', 64.0, 35.0, 90, mpn='0603 10k 1%', lcsc='C25804')
add('C13', 'C0603', '10nF', 62.5, 44.2, 0, mpn='0603 10nF 50V X7R', lcsc='C57112')
add('R18', 'R0603', '10k', 66.0, 35.0, 90, mpn='0603 10k 1%', lcsc='C25804')
add('C14', 'C0603', '10nF', 65.9, 44.2, 0, mpn='0603 10nF 50V X7R', lcsc='C57112')
add('R19', 'R0603', '10k', 68.0, 35.0, 90, mpn='0603 10k 1%', lcsc='C25804')
add('C15', 'C0603', '10nF', 69.3, 44.2, 0, mpn='0603 10nF 50V X7R', lcsc='C57112')

# ---- OLED connector (module on the lid) + I2C pull-ups
add('J8', 'XH4', 'OLED', 13.4, 59.4, 0, asm='tht', mpn='JST B4B-XH-A(LF)(SN)', lcsc='C144395')
add('R15', 'R0603', '4.7k', 26.4, 40.4, 90, mpn='0603 4.7k', lcsc='C23162')
add('R16', 'R0603', '4.7k', 28.2, 40.4, 90, mpn='0603 4.7k', lcsc='C23162')

# ---- CC1101 radio module on the board (antenna via the module's IPEX socket)
add('U7', 'E07', 'E07-400M10S', 73.0, 54.5, 90, mpn='Ebyte E07-400M10S (CC1101 433 MHz, IPEX antenna socket)', lcsc='C2965513')
add('TP1', 'TP', '+5V', 43.8, 23.4, asm='none')
add('TP2', 'TP', '+3V3', 43.8, 28.5, asm='none')
add('TP3', 'TP', 'GND', 43.8, 33.5, asm='none')

# ---- passives for AC/dry inputs
add('R6', 'R0603', '22k', 26.4, 30.4, 90, mpn='0603 22k', lcsc='C31850')

MOUNT_HOLES = [(3.2, 61.0), (83.2, 41.0), (22.4, 3.2), (83.2, 3.2)]
MH_DRILL = 3.2
ANTENNA_KEEPOUT = (40.0, 63.9, 60.0, BOARD_H)      # no copper pour under the module's antenna end


# ---------------------------------------------------------------- nets
def U(n):
    return f'U1.{n}'
GPIO = {4: '4', 5: '5', 6: '6', 7: '7', 15: '8', 16: '9', 17: '10', 18: '11', 8: '12', 19: '13', 20: '14',
        3: '15', 46: '16', 9: '17', 10: '18', 11: '19', 12: '20', 13: '21', 14: '22', 21: '23', 47: '24', 48: '25',
        45: '26', 0: '27', 35: '28', 36: '29', 37: '30', 38: '31', 39: '32', 40: '33', 41: '34', 42: '35',
        2: '38', 1: '39'}
def gp(n):
    return [U(GPIO[n])]

# Pin map (firmware gas_hw.py follows this)
PINMAP = dict(VBAT=9, AC=4, DRY=48, BUZZ=47, LED_RUN=38, LED_FLT=2, SDA=5, SCL=6,
              ENC_A=42, ENC_B=41, ENC_SW=40, BTN=39, CSN=10, MOSI=11, SCK=12, MISO=13, GDO0=14, GDO2=21)
M = PINMAP

NETS = {
    # mains
    'AC_L': ['J14.1', 'R20.1'], 'AC_L2': ['R20.2', 'R21.1'], 'AC_LO': ['R21.2', 'U5.1'],
    'AC_N': ['J14.2', 'R22.1'], 'AC_N2': ['R22.2', 'R23.1'], 'AC_NO': ['R23.2', 'U5.2'],
    'IN_AC': ['U5.4', 'R6.1'] + gp(M['AC']),
    # power: battery -> fuse -> diode -> MP9486A buck (5 V) -> D3 -> +5V ; USB -> D5 -> +5V ; AP2114H -> 3.3 V
    'VBAT_IN': ['J1.1', 'F1.1'],
    'VBAT_F': ['F1.2', 'D1.A'],
    'VBAT_P': ['D1.K', 'D2.K', 'C1.1', 'C1B.1', 'U2.3', 'U2B.1', 'R1.1'],
    'SW': ['U2.5', 'D7.K', 'L1.1', 'C3.2'],
    'BST': ['U2.4', 'C3.1'],
    'BUCK_EN': ['U2.6', 'U2.7'],
    'FB': ['U2.1', 'R24.2', 'R25.1', 'C16.2'],
    '+5R': ['L1.2', 'C12.1', 'C2.1', 'R24.1', 'C16.1', 'D3.A', 'U2B.3'],
    'VBUS': ['J5.V1', 'J5.V2', 'D5.A', 'U6.5'],
    '+5V': ['D3.K', 'D5.K', 'C5.1', 'U3.3', 'C6.1', 'R3.1', 'BZ1.+', 'D6.K', 'J13.1', 'TP1.1'],
    '+3V3': ['U3.2', 'U3.4', 'C7.1', 'C9.1', 'C17.1', 'C10.1', U(2), 'R5.1', 'R4.2', 'R6.2', 'R15.2', 'R16.2',
             'R17.2', 'R18.2', 'R19.2', 'J8.2', 'J9.4', 'U7.9', 'R14.1', 'TP2.1'],
    'LED_OB': ['R14.2', 'D8.A'],
    'ADC_VBAT': ['R1.2', 'R2.1', 'C4.1'] + gp(M['VBAT']),
    # ESP32 support + USB
    'EN': [U(3), 'R5.2', 'C11.1', 'SW1.1'],
    'BOOT': gp(0) + ['SW2.1'],
    'USB_DP': gp(20) + ['J5.A6', 'J5.B6', 'U6.1'],
    'USB_DM': gp(19) + ['J5.A7', 'J5.B7', 'U6.3'],
    'CC1': ['J5.A5', 'R7.1'], 'CC2': ['J5.B5', 'R8.1'],
    # dry contact
    'DRY_WET': ['R3.2', 'J2.1'],
    'DRY_RET': ['J2.2', 'U4.1', 'D4.K'],
    'IN_DRY': ['U4.4', 'R4.1', 'C8.1'] + gp(M['DRY']),
    # buzzer
    'BUZZ': gp(M['BUZZ']) + ['R10.1'], 'Q1_B': ['R10.2', 'Q1.1'], 'BZ_N': ['Q1.3', 'BZ1.-', 'D6.A'],
    # lid LEDs: common anode on +5 V (J13-1); each cathode returns through 1 k. RUN and FAULT are switched by Q2/Q3.
    'LED_PWR_K': ['J13.2', 'R11.1'],
    'LED_RUN_K': ['J13.3', 'R12.1'], 'RUN_C': ['R12.2', 'Q2.3'], 'LED_RUN': gp(M['LED_RUN']) + ['R26.1'], 'Q2_B': ['R26.2', 'Q2.1'],
    'LED_FLT_K': ['J13.4', 'R13.1'], 'FLT_C': ['R13.2', 'Q3.3'], 'LED_FLT': gp(M['LED_FLT']) + ['R27.1'], 'Q3_B': ['R27.2', 'Q3.1'],
    # panel
    'SDA': gp(M['SDA']) + ['R15.1', 'J8.4'], 'SCL': gp(M['SCL']) + ['R16.1', 'J8.3'],
    'ENC_A': gp(M['ENC_A']) + ['R17.1', 'J9.1', 'C13.1'], 'ENC_B': gp(M['ENC_B']) + ['R18.1', 'J9.2', 'C14.1'],
    'ENC_SW': gp(M['ENC_SW']) + ['R19.1', 'J9.3', 'C15.1'], 'BTN': gp(M['BTN']) + ['J12.1'],
    # CC1101 module U7 (E07-400M10S): 14 GDO2, 15 GDO0, 16 MISO, 17 MOSI, 18 SCK, 19 CSN, 9 VCC
    'RF_GDO0': gp(M['GDO0']) + ['U7.15'], 'RF_CSN': gp(M['CSN']) + ['U7.19'], 'RF_SCK': gp(M['SCK']) + ['U7.18'],
    'RF_MOSI': gp(M['MOSI']) + ['U7.17'], 'RF_MISO': gp(M['MISO']) + ['U7.16'], 'RF_GDO2': gp(M['GDO2']) + ['U7.14'],
    'GND': ['J1.2', 'D2.A', 'C1.2', 'C1B.2', 'U2.8', 'U2.EP', 'U2B.2', 'D7.A', 'R25.2', 'C12.2', 'C2.2', 'C5.2',
            'U3.1', 'C6.2', 'C7.2', 'C9.2', 'C17.2', 'C10.2', 'D8.K',
            'R2.2', 'C4.2', 'R11.2', 'Q2.2', 'Q3.2', 'U4.2', 'D4.A', 'U4.3', 'C8.2', 'U5.3', 'Q1.2',
            'C11.2', 'SW1.4', 'SW2.4', 'R7.2', 'R8.2', 'U6.2', U(1), U(40), 'U1.EP',
            'J5.G1', 'J5.G2', 'J5.S1', 'J5.S2', 'J5.S3', 'J5.S4',
            'C13.2', 'C14.2', 'C15.2', 'J9.5', 'J12.2', 'J8.1', 'TP3.1',
            'U7.1', 'U7.2', 'U7.3', 'U7.4', 'U7.5', 'U7.11', 'U7.12', 'U7.20', 'U7.22'],
}
MAINS_NETS = {'AC_L', 'AC_L2', 'AC_LO', 'AC_N', 'AC_N2', 'AC_NO'}
HV_NETS = {'VBAT_IN', 'VBAT_F', 'VBAT_P', 'SW', 'BST'}
WIDTH = {'VBAT_IN': 0.8, 'VBAT_F': 0.8, 'VBAT_P': 0.8, '+5R': 0.6, '+5V': 0.6, 'VBUS': 0.4, '+3V3': 0.5,
         'BZ_N': 0.4, 'DRY_WET': 0.3, 'DRY_RET': 0.3, 'SW': 0.6, 'BST': 0.3}
for _n in MAINS_NETS:
    WIDTH[_n] = 0.6
DEFAULT_W = 0.25
CLR = 0.15               # JLCPCB minimum is 0.1 mm
HV_CLR = 0.5
MAINS_CLR = 5.0          # mains <-> anything else
MAINS_MAINS_CLR = 2.5    # between different mains nets
LOW_DIFF = {('AC_LO', 'AC_NO'), ('AC_NO', 'AC_LO')}
VIA_D, VIA_DRILL = 0.6, 0.3


# ---------------------------------------------------------------- geometry helpers
def rot(x, y, r):
    a = math.radians(r)
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def place(ref, lx, ly):
    c = C[ref]
    rx, ry = rot(lx, ly, c['rot'])
    return round(c['x'] + rx, 4), round(c['y'] + ry, 4)


def pads_world():
    out = {}
    for ref, c in C.items():
        fp = FOOTPRINTS[c['fp']]
        quarter = int(round(c['rot'] / 90)) % 2 == 1
        for p in fp['pads']:
            x, y = place(ref, p['x'], p['y'])
            w, h = (p['h'], p['w']) if quarter else (p['w'], p['h'])
            dr = p['drill']
            if dr and quarter:
                dr = (dr[1], dr[0])
            out[f"{ref}.{p['name']}"] = dict(x=x, y=y, sh=p['sh'], w=w, h=h, drill=dr, layers=p['layers'],
                                             paste=p['paste'], ref=ref, pin=p['name'])
    return out


def net_of():
    return {p: n for n, pl in NETS.items() for p in pl}


def stubs_world():
    """fixed copper from footprints: list of dict(net, layer, pts, w)"""
    nof = net_of()
    out = []
    for ref, c in C.items():
        for (pad, lay, pts, w) in FOOTPRINTS[c['fp']].get('stubs', []):
            out.append(dict(net=nof[f'{ref}.{pad}'], layer=0 if lay == 'T' else 1, pts=[place(ref, x, y) for x, y in pts], w=w))
    return out


def fvias_world():
    nof = net_of()
    out = []
    for ref, c in C.items():
        for (pad, x, y) in FOOTPRINTS[c['fp']].get('fvias', []):
            X, Y = place(ref, x, y)
            out.append(dict(net=nof[f'{ref}.{pad}'], x=X, y=Y))
    return out


def terms_world():
    """virtual pads where the router picks up fixed fan-out copper"""
    nof = net_of()
    out = {}
    for ref, c in C.items():
        for (pad, x, y, layers) in FOOTPRINTS[c['fp']].get('terms', []):
            X, Y = place(ref, x, y)
            out[f'{ref}.~{pad}'] = dict(x=X, y=Y, sh='C', w=0.6, h=0.6, drill=None, layers=layers, paste=False,
                                       ref=ref, pin='~' + pad, virtual=True, net=nof[f'{ref}.{pad}'])
    return out


def npth_world():
    out = [(x, y, MH_DRILL) for x, y in MOUNT_HOLES]
    for ref, c in C.items():
        for (x, y, d) in FOOTPRINTS[c['fp']].get('npth', []):
            X, Y = place(ref, x, y)
            out.append((X, Y, d))
    return out


def paste_extra_world():
    out = []
    for ref, c in C.items():
        for (x, y, w, h) in FOOTPRINTS[c['fp']].get('paste_extra', []):
            X, Y = place(ref, x, y)
            out.append((X, Y, w, h))
    return out


def courtyards():
    out = {}
    for ref, c in C.items():
        x0, y0, x1, y1 = FOOTPRINTS[c['fp']]['court']
        pts = [rot(x, y, c['rot']) for x, y in ((x0, y0), (x1, y1), (x0, y1), (x1, y0))]
        xs = [p[0] + c['x'] for p in pts]; ys = [p[1] + c['y'] for p in pts]
        out[ref] = (min(xs), min(ys), max(xs), max(ys))
    return out
