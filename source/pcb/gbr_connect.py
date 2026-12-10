"""Exact (vector) connectivity check of a Gerber copper layer: copper pieces that merely sit near each other
(a gap of even 0.001 mm) are NOT joined. Catches gaps a pixel raster hides.
usage: gbr_connect.py layer.gbl  x,y[,x,y...]   -> prints which probe points share the copper piece of the first one"""
import re, sys, math
from collections import defaultdict
EPS = 1e-6

def parse(fn):
    t = open(fn).read()
    dec = int(re.search(r'%FSLAX\d(\d)', t).group(1)); sc = 10 ** dec
    ap = {}
    for m in re.finditer(r'%ADD(\d+)([CRO]),([\d.]+)(?:X([\d.]+))?\*%', t):
        w = float(m.group(3)); ap[m.group(1)] = (m.group(2), w, float(m.group(4)) if m.group(4) else w)
    prims, cur, x, y, reg = [], None, 0, 0, None
    for cmd in re.findall(r'(?:%LP[DC]\*%)|(?:G3[67]\*)|(?:D\d+\*)|(?:X-?\d+Y-?\d+D0[123]\*)', t):
        if cmd.startswith('%LPC'): raise SystemExit('clear polarity not supported')
        if cmd.startswith('%LP'): continue
        if cmd == 'G36*': reg = []; continue
        if cmd == 'G37*':
            xs = [p[0] for p in reg]; ys = [p[1] for p in reg]
            assert len(set(reg)) == 4, 'only rectangular regions supported'
            prims.append(('rect', min(xs), min(ys), max(xs), max(ys))); reg = None; continue
        m = re.match(r'D(\d+)\*', cmd)
        if m: cur = ap.get(m.group(1)); continue
        m = re.match(r'X(-?\d+)Y(-?\d+)D0([123])', cmd)
        nx, ny, op = int(m.group(1)) / sc, int(m.group(2)) / sc, m.group(3)
        if reg is not None: reg.append((nx, ny)); x, y = nx, ny; continue
        if op == '3':
            k, w, h = cur
            if k == 'C': prims.append(('cap', nx, ny, nx, ny, w / 2))
            elif k == 'R': prims.append(('rect', nx - w / 2, ny - h / 2, nx + w / 2, ny + h / 2))
            else:
                if w >= h: d = (w - h) / 2; prims.append(('cap', nx - d, ny, nx + d, ny, h / 2))
                else: d = (h - w) / 2; prims.append(('cap', nx, ny - d, nx, ny + d, w / 2))
        elif op == '1':
            prims.append(('cap', x, y, nx, ny, cur[1] / 2))
        x, y = nx, ny
    return prims

def seg_seg(a, b, c, d):
    def dps(p, a, b):
        ax, ay = a; bx, by = b; px, py = p; dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
        return math.hypot(px - ax - t * dx, py - ay - t * dy)
    def cross(o, p, q): return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    d1, d2, d3, d4 = cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 * d2 != 0 and d3 * d4 != 0: return 0.0
    return min(dps(a, c, d), dps(b, c, d), dps(c, a, b), dps(d, a, b))

def rect_pt(r, p):
    _, x0, y0, x1, y1 = r; dx = max(x0 - p[0], 0, p[0] - x1); dy = max(y0 - p[1], 0, p[1] - y1); return math.hypot(dx, dy)

def dist(a, b):
    if a[0] == 'rect' and b[0] == 'rect':
        dx = max(a[1] - b[3], b[1] - a[3], 0); dy = max(a[2] - b[4], b[2] - a[4], 0); return math.hypot(dx, dy)
    if a[0] == 'rect': a, b = b, a
    if b[0] == 'rect':
        p, q, r = (a[1], a[2]), (a[3], a[4]), a[5]
        if rect_pt(b, p) == 0 or rect_pt(b, q) == 0: return -r
        _, x0, y0, x1, y1 = b; cs = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        return min(seg_seg(p, q, cs[i], cs[(i + 1) % 4]) for i in range(4)) - r
    return seg_seg((a[1], a[2]), (a[3], a[4]), (b[1], b[2]), (b[3], b[4])) - a[5] - b[5]

def bbox(p):
    if p[0] == 'rect': return p[1], p[2], p[3], p[4]
    r = p[5]; return min(p[1], p[3]) - r, min(p[2], p[4]) - r, max(p[1], p[3]) + r, max(p[2], p[4]) + r

def components(prims):
    par = list(range(len(prims)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    grid = defaultdict(list); G = 1.0
    for i, p in enumerate(prims):
        x0, y0, x1, y1 = bbox(p)
        for gx in range(int(x0 // G), int(x1 // G) + 1):
            for gy in range(int(y0 // G), int(y1 // G) + 1): grid[(gx, gy)].append(i)
    for cell in grid.values():
        for a in range(len(cell)):
            for b in range(a + 1, len(cell)):
                i, j = cell[a], cell[b]
                if f(i) != f(j) and dist(prims[i], prims[j]) <= EPS: par[f(i)] = f(j)
    return f

def piece_at(prims, f, x, y):
    for i, p in enumerate(prims):
        if dist(p, ('cap', x, y, x, y, 0)) <= EPS: return f(i)
    return None

if __name__ == '__main__':
    prims = parse(sys.argv[1]); f = components(prims)
    pts = [tuple(map(float, a.split(','))) for a in sys.argv[2:]]
    ref = piece_at(prims, f, *pts[0])
    for p in pts: print(p, 'CONNECTED' if piece_at(prims, f, *p) == ref else 'OPEN')
