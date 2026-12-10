"""Write RS-274X Gerbers, Excellon drills (with routed slots), and JLCPCB assembly files (BOM + CPL) for PCB Rev A."""
import json, os, math, csv
import numpy as np
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties
from matplotlib.path import Path
import board as B

OUT = 'gerbers'
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    os.remove(os.path.join(OUT, f))
NAME = 'GenAutoStart_RevA'
routes = json.load(open('routes.json'))
pads = B.pads_world()
terms = B.terms_world()
pour = np.load('pour.npy')
PR = 0.05
FONT = FontProperties(family='DejaVu Sans', weight='bold')
MASK_EXP = 0.05


def fmt(v):
    return str(int(round(v * 1e6)))


class Gerber:
    def __init__(self, func):
        self.ap, self.body, self.func, self.pol = {}, [], func, 'D'

    def use(self, kind, w, h=None):
        key = (kind, round(w, 4), round(h if h is not None else w, 4))
        if key not in self.ap:
            self.ap[key] = 10 + len(self.ap)
        self.body.append(f'D{self.ap[key]}*')

    def flash(self, x, y):
        self.body.append(f'X{fmt(x)}Y{fmt(y)}D03*')

    def line(self, x0, y0, x1, y1):
        self.body += [f'X{fmt(x0)}Y{fmt(y0)}D02*', f'X{fmt(x1)}Y{fmt(y1)}D01*']

    def polyline(self, pts):
        self.body.append(f'X{fmt(pts[0][0])}Y{fmt(pts[0][1])}D02*')
        for x, y in pts[1:]:
            self.body.append(f'X{fmt(x)}Y{fmt(y)}D01*')

    def polarity(self, p):
        if p != self.pol:
            self.body.append(f'%LP{p}*%'); self.pol = p

    def region(self, pts):
        self.body.append('G36*')
        self.polyline(list(pts) + [pts[0]])
        self.body.append('G37*')

    def write(self, fn):
        hdr = ['G04 Gen Auto-Start PCB Rev A board script*', f'%TF.FileFunction,{self.func}*%',
               '%FSLAX46Y46*%', '%MOMM*%', '%LPD*%', 'G01*', 'G75*']
        for (kind, w, h), n in self.ap.items():
            hdr.append(f'%ADD{n}C,{w:.4f}*%' if kind == 'C' else f'%ADD{n}{kind},{w:.4f}X{h:.4f}*%')
        if self.pol != 'D':
            self.body.append('%LPD*%')
        open(os.path.join(OUT, fn), 'w').write('\n'.join(hdr + self.body + ['M02*']) + '\n')


def flash_pad(g, p, exp=0.0):
    w, h = p['w'] + 2 * exp, p['h'] + 2 * exp
    if p['sh'] == 'C':
        g.use('C', w)
    else:
        g.use(p['sh'], w, h)
    g.flash(p['x'], p['y'])


def on(p, L):
    return L in p['layers']


# ---------------------------------------------------------------- copper
for L, li, fn, func in (('T', 0, f'{NAME}-F_Cu.gtl', 'Copper,L1,Top'), ('B', 1, f'{NAME}-B_Cu.gbl', 'Copper,L2,Bot')):
    g = Gerber(func)
    if L == 'B':
        prev, rects = {}, []
        for j in range(pour.shape[1]):
            col = pour[:, j]
            runs = []
            if col.any():
                d = np.diff(np.concatenate([[0], col.astype(np.int8), [0]]))
                runs = list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))
            cur = {}
            for r in runs:
                cur[r] = prev.pop(r) if r in prev else j
            for r, j0 in prev.items():
                rects.append((r[0], r[1], j0, j))
            prev = cur
        for r, j0 in prev.items():
            rects.append((r[0], r[1], j0, pour.shape[1]))
        for (i0, i1, j0, j1) in rects:
            x0, x1 = i0 * PR - PR / 2, (i1 - 1) * PR + PR / 2
            y0, y1 = j0 * PR - PR / 2, (j1 - 1) * PR + PR / 2
            g.region([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        print('pour rectangles:', len(rects))
        # Draw each thermal spoke as a real track as well. The pour rectangles stop on pixel edges, which left a
        # 0.025 mm gap against a pad with a straight edge (an earlier prototype left J8 pin 1 unconnected to ground). The track
        # runs from the pad centre into the pour, so the spoke overlaps both for certain.
        PRr = PR
        for k in B.NETS['GND']:
            p = pads[k]
            if not p['drill']:
                continue
            Ls = max(p['w'], p['h']) / 2 + 0.3 + 0.4
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ex, ey = p['x'] + dx * (Ls - 0.1), p['y'] + dy * (Ls - 0.1)
                i, j = int(round(ex / PRr)), int(round(ey / PRr))
                if 0 <= i < pour.shape[0] and 0 <= j < pour.shape[1] and pour[i, j]:
                    g.use('C', 0.4); g.line(p['x'], p['y'], ex, ey)
    for p in list(pads.values()) + list(terms.values()):
        if on(p, L):
            flash_pad(g, p)
    for s in B.stubs_world():
        if s['layer'] == li:
            g.use('C', s['w']); g.polyline(s['pts'])
    for s in routes['segments']:
        if s['layer'] == li:
            g.use('C', s['w']); g.line(s['x0'], s['y0'], s['x1'], s['y1'])
    g.use('C', B.VIA_D)
    for v in routes['vias']:
        g.flash(v['x'], v['y'])
    g.write(fn)

# ---------------------------------------------------------------- solder mask (vias tented)
for L, fn, func in (('T', f'{NAME}-F_Mask.gts', 'Soldermask,Top'), ('B', f'{NAME}-B_Mask.gbs', 'Soldermask,Bot')):
    g = Gerber(func)
    for p in pads.values():
        if on(p, L):
            flash_pad(g, p, MASK_EXP)
    g.write(fn)

# ---------------------------------------------------------------- paste (SMD pads only; module ground pad as 9 squares)
g = Gerber('Paste,Top')
for p in pads.values():
    if p['paste'] and not p['drill']:
        flash_pad(g, p)
for (x, y, w, h) in B.paste_extra_world():
    g.use('R', w, h); g.flash(x, y)
g.write(f'{NAME}-F_Paste.gtp')

# ---------------------------------------------------------------- silkscreen
def text_polys(s, x, y, h, anchor='c', rot=0):
    tp = TextPath((0, 0), s, size=1.0, prop=FONT)
    polys = tp.to_polygons(); ext = tp.get_extents()
    k = h / 0.73
    w = ext.width * k
    ox = {'c': -w / 2, 'l': 0, 'r': -w}[anchor] - ext.x0 * k
    oy = -h / 2
    a = math.radians(rot)
    out = []
    for poly in polys:
        out.append([(x + (px * k + ox) * math.cos(a) - (py * k + oy) * math.sin(a),
                     y + (px * k + ox) * math.sin(a) + (py * k + oy) * math.cos(a)) for px, py in poly])
    res = []
    for i, p in enumerate(out):
        depth = sum(1 for j, q in enumerate(out) if i != j and Path(q).contains_point(p[0]))
        res.append((p, depth % 2 == 1))
    return res, w


silk_lines, silk_texts = [], []
for ref, c in B.C.items():
    fp = B.FOOTPRINTS[c['fp']]
    for prim in fp['body']:
        if prim[0] == 'rect':
            _, x0, y0, x1, y1 = prim
            pts = [B.place(ref, x0, y0), B.place(ref, x1, y0), B.place(ref, x1, y1), B.place(ref, x0, y1)]
            for a, b in zip(pts, pts[1:] + pts[:1]):
                silk_lines.append((*a, *b))
        elif prim[0] == 'line':
            _, x0, y0, x1, y1 = prim
            silk_lines.append((*B.place(ref, x0, y0), *B.place(ref, x1, y1)))
        elif prim[0] == 'circ':
            _, cx, cy, r = prim
            pts = [B.place(ref, cx + r * math.cos(2 * math.pi * k / 40), cy + r * math.sin(2 * math.pi * k / 40)) for k in range(41)]
            for a, b in zip(pts, pts[1:]):
                silk_lines.append((*a, *b))
    x0, y0, x1, y1 = B.courtyards()[ref]
    if ref in ('U1', 'J5'):
        continue
    if c['fp'] in ('TERM2', 'HDR2', 'HDR4', 'HDR8', 'XH2', 'XH4', 'XH5', 'XH8', 'R0603', 'C0603', 'R0805', 'C0805', 'LED0805', 'F1206', 'SOD123', 'C1210', 'TP', 'TACT5', 'E07', 'TANT6032', 'SOT236'):
        continue
    vertical = (y1 - y0) > (x1 - x0) * 1.3
    silk_texts.append((ref, (x0 + x1) / 2, (y0 + y1) / 2, 0.7 if c['fp'][1:] in ('0603',) else 0.8, 'c', 90 if vertical else 0))
# board-edge-clipped module outline: drop silk beyond the board
silk_lines = [l for l in silk_lines if max(l[1], l[3]) <= B.BOARD_H - 0.2 and min(l[1], l[3]) >= 0.2]
for ref, (a_, b_) in {'J14': ('AC L', 'AC N'), 'J1': ('BAT+', 'BAT-'), 'J2': ('DRY', 'DRY')}.items():
    p1, p2 = pads[f'{ref}.1'], pads[f'{ref}.2']
    silk_texts.append((a_, p1['x'], 1.6, 0.8, 'c', 0)); silk_texts.append((b_, p2['x'], 1.6, 0.8, 'c', 0))
    silk_texts.append((ref, (p1['x'] + p2['x']) / 2, 8.6, 0.8, 'c', 0))
XH_LABELS = {'J8': (('GND', 'VCC', 'SCL', 'SDA'), 'J8 OLED', 'below'),
             'J9': (('A', 'B', 'SW', '+', 'GND'), 'J9 ENCODER', 'above'),
             'J12': (('BTN', 'GND'), 'J12 BACK', 'below'),
             'J13': (('+5V', 'PWR', 'RUN', 'FLT'), 'J13 LEDS', 'left')}
for ref, (labs, name, where) in XH_LABELS.items():
    c = B.C[ref]
    vert = int(round(c['rot'] / 90)) % 2 == 1
    for i, s_ in enumerate(labs):
        p = pads[f'{ref}.{i+1}']
        if vert:
            silk_texts.append((s_, p['x'] - 2.05, p['y'], 0.55, 'c', 0))
        else:
            silk_texts.append((s_, p['x'], p['y'] + 1.62, 0.55, 'c', 0))
    x0, y0, x1, y1 = B.courtyards()[ref]
    if where == 'above':
        silk_texts.append((name, (x0 + x1) / 2, y1 + 0.75, 0.7, 'c', 0))
    elif where == 'below':
        silk_texts.append((name, (x0 + x1) / 2, y0 - 0.75, 0.7, 'c', 0))
    else:
        silk_texts.append((name, x0 - 0.3, (y0 + y1) / 2, 0.7, 'r', 0))
for ref, s_ in (('SW1', 'RESET'), ('SW2', 'BOOT')):
    x0, y0, x1, y1 = B.courtyards()[ref]
    silk_texts.append((s_, (x0 + x1) / 2, y1 + 0.7, 0.7, 'c', 0))
for ref, s_ in (('TP1', '5V'), ('TP2', '3V3'), ('TP3', 'GND')):
    p = pads[f'{ref}.1']
    silk_texts.append((s_, p['x'] - 1.2, p['y'], 0.6, 'r', 0))
x0, y0, x1, y1 = B.courtyards()['U7']
silk_texts.append(('RADIO E07-400M10S', (x0 + x1) / 2 - 1.0, (y0 + y1) / 2 - 1.6, 0.7, 'c', 0))
silk_texts.append(('ANT >', x1 - 5.2, (y0 + y1) / 2 + 1.6, 0.7, 'c', 0))
silk_texts.append(('PWR', 30.0, 63.0, 0.55, 'c', 0))
silk_texts.append(('GEN AUTO-START REV A', 50.0, 42.0, 1.0, 'c', 0))
silk_texts.append(('BATT IN 12-60VDC', 50.0, 40.5, 0.75, 'c', 0))
silk_texts.append(('DANGER 120/240VAC', 9.4, 36.4, 0.85, 'c', 0))
silk_texts.append(('MAINS ZONE', 9.4, 35.0, 0.75, 'c', 0))
silk_texts.append(('USB-C', 4.6, 53.2, 0.7, 'c', 0))
zx, zy = 19.0, 34.2
for (x0, y0, x1, y1) in ((0.6, zy, zx, zy), (zx, 0.6, zx, zy)):
    n = int(math.hypot(x1 - x0, y1 - y0) / 1.0)
    for k in range(0, n, 2):
        t0, t1 = k / n, (k + 1) / n
        silk_lines.append((x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0, x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1))

g = Gerber('Legend,Top')
g.use('C', 0.15)
for (x0, y0, x1, y1) in silk_lines:
    g.line(x0, y0, x1, y1)
for (s, x, y, h, an, rt) in silk_texts:
    polys, w = text_polys(s, x, y, h, an, rt)
    xs_ = [p[0] for pl, _ in polys for p in pl]; ys_ = [p[1] for pl, _ in polys for p in pl]
    if min(xs_) < 0.3 or min(ys_) < 0.3 or max(xs_) > B.BOARD_W - 0.3 or max(ys_) > B.BOARD_H - 0.3:
        print('SILK OFF BOARD:', s)
    for pl, hole in polys:
        if not hole:
            g.polarity('D'); g.region(pl)
    for pl, hole in polys:
        if hole:
            g.polarity('C'); g.region(pl)
    g.polarity('D')
g.write(f'{NAME}-F_Silkscreen.gto')
json.dump(dict(lines=silk_lines, texts=silk_texts), open('silk.json', 'w'))

# ---------------------------------------------------------------- outline (rounded rectangle + milled isolation slot)
g = Gerber('Profile,NP')
g.use('C', 0.1)
r = 1.5
W, H = B.BOARD_W, B.BOARD_H
pts = []
for (cx, cy, a0) in ((W - r, r, -90), (W - r, H - r, 0), (r, H - r, 90), (r, r, 180)):
    for k in range(10):
        a = math.radians(a0 + 10 * k)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
pts.append(pts[0])
g.polyline(pts)
for (x0, y0, x1, y1) in B.SLOTS:
    g.polyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
g.write(f'{NAME}-Edge_Cuts.gm1')


# ---------------------------------------------------------------- drills (round holes + G85 routed slots)
def excellon(fn, holes, plated):
    """holes: (x, y, dw, dh). dw == dh -> round; else oblong slot along the longer axis."""
    tools = sorted({round(min(dw, dh), 3) for (_, _, dw, dh) in holes})
    L = ['M48', '; Gen Auto-Start PCB Rev A', f'; {"PLATED" if plated else "NON-PLATED"} THROUGH HOLES', 'FMAT,2', 'METRIC,TZ']
    L += [f'T{i+1}C{d:.3f}' for i, d in enumerate(tools)]
    L += ['%', 'G90', 'G05']
    for i, d in enumerate(tools):
        L.append(f'T{i+1}')
        for (x, y, dw, dh) in holes:
            if round(min(dw, dh), 3) != d:
                continue
            if abs(dw - dh) < 1e-6:
                L.append(f'X{x:.3f}Y{y:.3f}')
            else:
                hl = (max(dw, dh) - min(dw, dh)) / 2
                if dw > dh:
                    L.append(f'X{x-hl:.3f}Y{y:.3f}G85X{x+hl:.3f}Y{y:.3f}')
                else:
                    L.append(f'X{x:.3f}Y{y-hl:.3f}G85X{x:.3f}Y{y+hl:.3f}')
    L += ['T0', 'M30']
    open(os.path.join(OUT, fn), 'w').write('\n'.join(L) + '\n')
    return len(holes), tools


pth = [(p['x'], p['y'], p['drill'][0], p['drill'][1]) for p in pads.values() if p['drill']]
pth += [(v['x'], v['y'], B.VIA_DRILL, B.VIA_DRILL) for v in routes['vias']]
print('PTH', excellon(f'{NAME}-PTH.drl', pth, True))
print('NPTH', excellon(f'{NAME}-NPTH.drl', [(x, y, d, d) for (x, y, d) in B.npth_world()], False))

# ---------------------------------------------------------------- JLCPCB assembly files
groups = {}
for ref, c in B.C.items():
    if c['asm'] not in ('smt', 'tht'):
        continue
    key = (c['lcsc'],) if c['lcsc'] else (c['val'], c['fp'], c['mpn'])
    groups.setdefault(key, []).append(ref)
def natkey(r):
    import re
    m = re.match(r'([A-Z]+)(\d+)([A-Z]*)', r)
    return (m.group(1), int(m.group(2)), m.group(3)) if m else (r, 0, '')
with open(os.path.join('..', 'docs', f'{NAME}_JLCPCB_BOM.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #', 'Manufacturer Part'])
    for key, refs in sorted(groups.items(), key=lambda kv: natkey(sorted(kv[1], key=natkey)[0])):
        refs = sorted(refs, key=natkey); c0 = B.C[refs[0]]
        vals = {B.C[r]['val'] for r in refs}
        w.writerow([c0['val'] if len(vals) == 1 else c0['mpn'], ','.join(refs), c0['fp'], c0['lcsc'], c0['mpn']])
# JLCPCB's library footprints are not all drawn in the same orientation as ours. These offsets were read from
# JLCPCB's own placement preview (pin-1 dots and polarity marks) and are added to the rotation in the CPL.
JLC_ROT = {'U2': -90, 'U3': -90, 'U4': -90, 'U5': -90, 'Q1': -90, 'Q2': -90, 'Q3': -90, 'U6': 180, 'C12': 180}
with open(os.path.join('..', 'docs', f'{NAME}_JLCPCB_CPL.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for ref, c in sorted(B.C.items(), key=lambda kv: natkey(kv[0])):
        if c['asm'] == 'smt':
            w.writerow([ref, f"{c['x']:.3f}mm", f"{c['y']:.3f}mm", 'Top', f"{(c['rot'] + JLC_ROT.get(ref, 0)) % 360:.0f}"])
        elif c['asm'] == 'tht':          # through-hole: body centre (footprint origin is pin 1)
            x0, y0, x1, y1 = B.courtyards()[ref]
            w.writerow([ref, f"{(x0 + x1) / 2:.3f}mm", f"{(y0 + y1) / 2:.3f}mm", 'Top', f"{c['rot'] % 360:.0f}"])
print('assembled parts:', sum(len(v) for v in groups.values()), 'lines:', len(groups),
      '(through-hole:', sum(1 for c in B.C.values() if c['asm'] == 'tht'), ')')
print('files:', sorted(os.listdir(OUT)))
