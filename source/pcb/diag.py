import json, sys
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
import board as B, router as RT
r = json.load(open('routes.json'))
f, ax = plt.subplots(figsize=(16, 12))
ax.add_patch(Rectangle((0, 0), B.BOARD_W, B.BOARD_H, fc='#123'))
for k, p in RT.allpads.items():
    c = '#d9b65c' if not p.get('virtual') else 'magenta'
    if p['sh'] == 'C':
        ax.add_patch(Circle((p['x'], p['y']), p['w'] / 2, fc=c, alpha=0.8))
    else:
        ax.add_patch(Rectangle((p['x'] - p['w'] / 2, p['y'] - p['h'] / 2), p['w'], p['h'], fc=c, alpha=0.8))
for s in r['segments']:
    ax.plot([s['x0'], s['x1']], [s['y0'], s['y1']], color='red' if s['layer'] == 0 else '#39f', lw=s['w'] * 4, alpha=0.8, solid_capstyle='round')
for s in B.stubs_world():
    xs, ys = zip(*s['pts']); ax.plot(xs, ys, color='orange', lw=s['w'] * 4)
for v in r['vias']:
    ax.add_patch(Circle((v['x'], v['y']), 0.3, fc='white'))
for ref, (x0, y0, x1, y1) in B.courtyards().items():
    ax.text((x0 + x1) / 2, (y0 + y1) / 2, ref, color='w', fontsize=7)
for n, pins in r['failed']:
    for p in pins:
        q = RT.allpads[p]; ax.add_patch(Circle((q['x'], q['y']), 1.2, fc='none', ec='lime', lw=2))
x0, x1, y0, y1 = [float(a) for a in sys.argv[2:6]] if len(sys.argv) > 5 else (-1, B.BOARD_W + 1, -1, B.BOARD_H + 1)
ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect('equal')
f.savefig(sys.argv[1], dpi=80, bbox_inches='tight')
