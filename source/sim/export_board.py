import sys, os, json, base64, io
HERE = os.path.dirname(os.path.abspath(__file__)); PCB = os.path.join(HERE, '..', 'pcb')
sys.path.insert(0, PCB)
import numpy as np
from PIL import Image
import board as B
r = json.load(open(os.path.join(PCB, 'routes.json')))
s = json.load(open(os.path.join(PCB, 'silk.json')))
pour = np.load(os.path.join(PCB, 'pour.npy'))          # [ix, iy] at 0.05 mm
nof = {}
for n, pins in B.NETS.items():
    for p in pins: nof[p] = n
R3 = lambda v: round(v, 3)
pads = []
for k, v in B.pads_world().items():
    d = v['drill']
    pads.append([v['ref'], v['pin'], R3(v['x']), R3(v['y']), v['sh'], R3(v['w']), R3(v['h']),
                 [R3(d[0]), R3(d[1])] if d else 0, 1 if 'B' in v['layers'] else 0, nof.get(k, '')])
segs = [[g['net'], g['layer'], R3(g['x0']), R3(g['y0']), R3(g['x1']), R3(g['y1']), g['w']] for g in r['segments']]
for st in B.stubs_world():
    for (a, b) in zip(st['pts'], st['pts'][1:]):
        segs.append([st['net'], st['layer'], R3(a[0]), R3(a[1]), R3(b[0]), R3(b[1]), st['w']])
vias = [[v['net'], R3(v['x']), R3(v['y'])] for v in r['vias']] + [[v['net'], R3(v['x']), R3(v['y'])] for v in B.fvias_world()]
court = B.courtyards()
def wpoly(ref, x0, y0, x1, y1):
    return [[round(v, 3) for v in B.place(ref, x, y)] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
def body_of(ref, c):
    fp = c['fp']; bd = B.FOOTPRINTS[fp]['body']
    out = {}
    if fp == 'BUZ12':
        ci = bd[0]; cx, cy = B.place(ref, ci[1], ci[2]); out['circ'] = [round(cx, 3), round(cy, 3), ci[3]]
    else:
        rects = [e for e in bd if e[0] == 'rect']
        if rects:
            r0 = rects[0]; out['poly'] = wpoly(ref, *r0[1:5])
            if len(rects) > 1 and fp in ('SMA', 'SOD123'): out['band'] = wpoly(ref, *rects[1][1:5])
        if fp == 'TANT6032': out['band'] = wpoly(ref, -3.0, -1.6, -2.2, 1.6)
        if fp == 'WROOM1': out['shield'] = wpoly(ref, -9.0, -9.5, 9.0, 10.0)
        if fp == 'TACT5': out['dot'] = [*[round(v, 3) for v in B.place(ref, 0, 0)], 1.3]
        dots = [e for e in bd if e[0] == 'circ']
        if dots and fp not in ('TACT5', 'BUZ12'): out['pin1'] = [*[round(v, 3) for v in B.place(ref, dots[0][1], dots[0][2])], dots[0][3]]
    return out
parts = {ref: {'val': c['val'], 'fp': c['fp'], 'court': [round(x, 2) for x in court[ref]], 'mpn': c['mpn'], 'lcsc': c['lcsc'],
               'asm': c['asm'], 'rot': c['rot'], 'body': body_of(ref, c)} for ref, c in B.C.items()}
# U1 pin names (WROOM-1 pinout)
inv = {str(pin): g for g, pin in B.GPIO.items()}
u1 = {}
for p in [v['pin'] for v in B.pads_world().values() if v['ref'] == 'U1']:
    if p in ('1', '40', '41', 'EP'): u1[p] = 'GND'
    elif p == '2': u1[p] = '3V3'
    elif p == '3': u1[p] = 'EN (reset)'
    elif p == '36': u1[p] = 'RXD0 (GPIO44)'
    elif p == '37': u1[p] = 'TXD0 (GPIO43)'
    elif p in inv:
        g = inv[p]; u1[p] = {43: 'TXD0 (GPIO43)', 44: 'RXD0 (GPIO44)', 19: 'GPIO19 / USB D−', 20: 'GPIO20 / USB D+', 0: 'GPIO0 / BOOT'}.get(g, f'GPIO{g}') if isinstance(g, int) else str(g)
    else: u1[p] = 'pin'
p2 = pour[::2, ::2].T[::-1]
img = Image.fromarray((p2 * 255).astype(np.uint8), 'L')
rgba = Image.new('RGBA', img.size, (74, 134, 216, 0)); rgba.putalpha(img.point(lambda v: 80 if v else 0))
buf = io.BytesIO(); rgba.save(buf, 'PNG', optimize=True)
data = dict(W=B.BOARD_W, H=B.BOARD_H, pads=pads, segs=segs, vias=vias, parts=parts, u1=u1,
            silk_lines=[[round(a, 2) for a in l] for l in s['lines']], silk_texts=s['texts'],
            holes=[[R3(x), R3(y), d] for x, y, d in B.npth_world()], slots=B.SLOTS, keepout=B.ANTENNA_KEEPOUT,
            mains=sorted(B.MAINS_NETS), pour='data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode(),
            failed=r['failed'], widths=B.WIDTH, default_w=B.DEFAULT_W)
open(os.path.join(HERE, 'board.json'), 'w').write(json.dumps(data, separators=(',', ':')))
print(len(pads), 'pads', len(segs), 'segs', len(vias), 'vias', len(json.dumps(data)) // 1024, 'KB; nets', len(B.NETS))
print('no net:', [(p[0], p[1]) for p in pads if not p[9]])
print({k: u1[k] for k in list(u1)[:41]})
