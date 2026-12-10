"""Placement sanity checks + quick placement plot."""
import itertools, sys
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
import board as B

pads = B.pads_world()
cy = B.courtyards()
issues = []
for n, pl in B.NETS.items():
    for p in pl:
        if p not in pads:
            issues.append(f'net {n}: missing pad {p}')
seen = {}
for n, pl in B.NETS.items():
    for p in pl:
        if p in seen:
            issues.append(f'pad {p} in {seen[p]} and {n}')
        seen[p] = n
for a, b in itertools.combinations(cy, 2):
    A, Bb = cy[a], cy[b]
    if A[0] < Bb[2] and Bb[0] < A[2] and A[1] < Bb[3] and Bb[1] < A[3]:
        issues.append(f'courtyard overlap {a} {b}')
for r, (x0, y0, x1, y1) in cy.items():
    if r == 'U1':
        y1 = min(y1, B.BOARD_H)
    if x0 < (-5 if r == 'J5' else 0) or y0 < 0 or x1 > B.BOARD_W or y1 > B.BOARD_H:
        issues.append(f'{r} outside board {x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}')
for (mx, my) in B.MOUNT_HOLES:
    for r, (x0, y0, x1, y1) in cy.items():
        if x0 - 3.0 < mx < x1 + 3.0 and y0 - 3.0 < my < y1 + 3.0:
            issues.append(f'mount hole ({mx},{my}) near {r}')
print('\n'.join(issues) or 'placement OK')

if len(sys.argv) > 1:
    f, ax = plt.subplots(figsize=(14, 10.5))
    ax.add_patch(Rectangle((0, 0), B.BOARD_W, B.BOARD_H, fc='#1f5c38'))
    ax.add_patch(Rectangle((1.5, 27.5), 35.4, 33.5, fc='none', ec='cyan', ls='--', lw=1))
    ax.text(3, 45, 'OLED module (above)', color='cyan')
    for r, (x0, y0, x1, y1) in cy.items():
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc='none', ec='yellow', lw=0.6))
        ax.text((x0 + x1) / 2, (y0 + y1) / 2, r, color='white', fontsize=7, ha='center', va='center')
    for k, p in pads.items():
        if p['sh'] == 'C':
            ax.add_patch(Circle((p['x'], p['y']), p['w'] / 2, fc='#d9b65c'))
        else:
            ax.add_patch(Rectangle((p['x'] - p['w'] / 2, p['y'] - p['h'] / 2), p['w'], p['h'], fc='#d9b65c'))
    for s in B.stubs_world():
        xs, ys = zip(*s['pts']); ax.plot(xs, ys, color='red', lw=1)
    for (x, y, d) in B.npth_world():
        ax.add_patch(Circle((x, y), d / 2, fc='black'))
    for (x0, y0, x1, y1) in B.SLOTS:
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc='black'))
    ax.set_xlim(-2, B.BOARD_W + 2); ax.set_ylim(-2, B.BOARD_H + 8); ax.set_aspect('equal')
    f.savefig(sys.argv[1], dpi=90, bbox_inches='tight')
