"""2-layer grid router for the board (SMD aware).
Layer 0 = top, 1 = bottom. SMD pads exist on top only. GND is not routed: every top-side GND pad gets a short
stitch to a via into the bottom GND pour. Fixed footprint fan-outs (USB-C) are painted first and joined at
virtual pads.
"""
import math, heapq, json, sys, time, os
import numpy as np
from scipy import ndimage
import board as B

R = float(os.environ.get('RES', '0.05'))
GRID = 0.3175
VIA_D, VIA_DRILL = B.VIA_D, B.VIA_DRILL
MARGIN = 0.08
EDGE_KEEP = 0.45

NX = int(math.ceil(B.BOARD_W / R)) + 1
NY = int(math.ceil(B.BOARD_H / R)) + 1
NI = int(B.BOARD_W / GRID) + 1
NJ = int(B.BOARD_H / GRID) + 1

pads = B.pads_world()
terms = B.terms_world()
allpads = dict(pads); allpads.update(terms)
net_of_pad = B.net_of()
for k, t in terms.items():
    net_of_pad[k] = t['net']
net_names = list(B.NETS.keys())
NC_BASE = 1000
pad_netid = {}
_nc = 0
for k in allpads:
    if k in net_of_pad:
        pad_netid[k] = net_names.index(net_of_pad[k])
    else:
        pad_netid[k] = NC_BASE + _nc; _nc += 1
HV_IDS = {net_names.index(n) for n in B.HV_NETS}
MAINS_IDS = {net_names.index(n) for n in B.MAINS_NETS}
GND_ID = net_names.index('GND')

xs = (np.arange(NX) * R)[:, None]
ys = (np.arange(NY) * R)[None, :]
LIDX = {'T': 0, 'B': 1}


def blank():
    return np.full((NX, NY), -1, dtype=np.int16)


def paint_circle(arr, cx, cy, r, val):
    i0, i1 = max(int((cx - r) / R) - 1, 0), min(int((cx + r) / R) + 2, NX)
    j0, j1 = max(int((cy - r) / R) - 1, 0), min(int((cy + r) / R) + 2, NY)
    sx = xs[i0:i1] - cx; sy = ys[:, j0:j1] - cy
    arr[i0:i1, j0:j1][sx * sx + sy * sy <= r * r] = val


def paint_rect(arr, cx, cy, hw, hh, val):
    i0, i1 = max(int(math.ceil((cx - hw) / R - 1e-9)), 0), min(int(math.floor((cx + hw) / R + 1e-9)) + 1, NX)
    j0, j1 = max(int(math.ceil((cy - hh) / R - 1e-9)), 0), min(int(math.floor((cy + hh) / R + 1e-9)) + 1, NY)
    arr[i0:i1, j0:j1] = val


def paint_seg(arr, x0, y0, x1, y1, w, val):
    r = w / 2
    i0, i1 = max(int((min(x0, x1) - r) / R) - 1, 0), min(int((max(x0, x1) + r) / R) + 2, NX)
    j0, j1 = max(int((min(y0, y1) - r) / R) - 1, 0), min(int((max(y0, y1) + r) / R) + 2, NY)
    px = xs[i0:i1] + 0 * ys[:, j0:j1]; py = ys[:, j0:j1] + 0 * xs[i0:i1]
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else np.clip(((px - x0) * dx + (py - y0) * dy) / L2, 0, 1)
    qx, qy = x0 + t * dx, y0 + t * dy
    arr[i0:i1, j0:j1][(px - qx) ** 2 + (py - qy) ** 2 <= r * r] = val


def paint_pad(arr, p, val, expand=0.0):
    w, h = p['w'] + 2 * expand, p['h'] + 2 * expand
    if p['sh'] == 'C':
        paint_circle(arr, p['x'], p['y'], w / 2, val)
    elif p['sh'] == 'R':
        paint_rect(arr, p['x'], p['y'], w / 2, h / 2, val)
    else:   # obround
        if w >= h:
            d = (w - h) / 2; paint_seg(arr, p['x'] - d, p['y'], p['x'] + d, p['y'], h, val)
        else:
            d = (h - w) / 2; paint_seg(arr, p['x'], p['y'] - d, p['x'], p['y'] + d, w, val)


def pad_layers(p):
    return [LIDX[l] for l in p['layers']]


def base_layers():
    L = [blank(), blank()]
    for k, p in allpads.items():
        for l in pad_layers(p):
            paint_pad(L[l], p, pad_netid[k])
    for s in B.stubs_world():
        nid = net_names.index(s['net'])
        for a, b in zip(s['pts'], s['pts'][1:]):
            paint_seg(L[s['layer']], a[0], a[1], b[0], b[1], s['w'], nid)
    for v in B.fvias_world():
        nid = net_names.index(v['net'])
        for l in (0, 1):
            paint_circle(L[l], v['x'], v['y'], VIA_D / 2, nid)
    edge = np.zeros((NX, NY), bool)
    e = int(round(EDGE_KEEP / R))
    edge[:e, :] = True; edge[-e - 1:, :] = True; edge[:, :e] = True; edge[:, -e - 1:] = True
    for l in (0, 1):
        L[l][edge] = -2
        for (x, y, d) in B.npth_world():
            paint_circle(L[l], x, y, d / 2 + 0.3, -2)
        for (x0, y0, x1, y1) in B.SLOTS:
            paint_rect(L[l], (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 0.4, (y1 - y0) / 2 + 0.4, -2)
    return L


class Router:
    def __init__(self):
        self.L = base_layers()
        self.segments = []
        self.vias = []
        self.failed = []

    def free_maps(self, nid, w, clr):
        is_mains = nid in MAINS_IDS
        HI, HJ = 2 * NI - 1, 2 * NJ - 1
        hx = (np.arange(HI) * GRID / 2 / R).round().astype(int).clip(0, NX - 1)
        hy = (np.arange(HJ) * GRID / 2 / R).round().astype(int).clip(0, NY - 1)
        free, vf = [], np.ones((NI, NJ), bool)
        exempt = {net_names.index(b) for (a, b) in B.LOW_DIFF if net_names.index(a) == nid}
        mains_list = list(MAINS_IDS - {nid} - exempt)
        hv_list = list(HV_IDS - {nid})
        for l in (0, 1):
            arr = self.L[l]
            other = (arr != -1) & (arr != nid)
            rules = [(other, clr)]
            mains_cu = np.isin(arr, mains_list)
            if is_mains:
                rules.append((mains_cu, B.MAINS_MAINS_CLR))
                rules.append((other & ~np.isin(arr, list(MAINS_IDS)) & (arr >= 0), B.MAINS_CLR))
            else:
                rules.append((mains_cu, B.MAINS_CLR))
                if nid not in HV_IDS:
                    rules.append((np.isin(arr, hv_list), B.HV_CLR))
            f = np.ones((HI, HJ), bool); fv = np.ones((NI, NJ), bool)
            for mask, c in rules:
                if not mask.any():
                    continue
                d = ndimage.distance_transform_edt(~mask) * R
                s_ = d[np.ix_(hx, hy)]
                f &= s_ >= w / 2 + c + MARGIN
                fv &= s_[::2, ::2] >= VIA_D / 2 + c + MARGIN
            free.append(f); vf &= fv
        return free, vf

    def node_xy(self, i, j):
        return i * GRID, j * GRID

    def pad_nodes(self, key):
        p = allpads[key]
        res = []
        if p['sh'] == 'C':
            r = p['w'] / 2 - 0.08
            ci, cj = round(p['x'] / GRID), round(p['y'] / GRID)
            for di in range(-3, 4):
                for dj in range(-3, 4):
                    x, y = (ci + di) * GRID, (cj + dj) * GRID
                    if math.hypot(x - p['x'], y - p['y']) <= r:
                        res.append((ci + di, cj + dj))
        else:
            hw, hh = p['w'] / 2 - 0.08, p['h'] / 2 - 0.08
            for i in range(int((p['x'] - hw) / GRID) - 1, int((p['x'] + hw) / GRID) + 2):
                for j in range(int((p['y'] - hh) / GRID) - 1, int((p['y'] + hh) / GRID) + 2):
                    x, y = i * GRID, j * GRID
                    if abs(x - p['x']) <= hw and abs(y - p['y']) <= hh:
                        res.append((i, j))
        if not res:
            res = [(round(p['x'] / GRID), round(p['y'] / GRID))]
        return res

    def pad_states(self, key):
        p = allpads[key]
        return [(l, i, j) for (i, j) in self.pad_nodes(key) for l in pad_layers(p)]

    def route_terms(self, name):
        """terminals for routing: pads, but footprint pads joined by fixed fan-out are replaced by their virtual pad."""
        out = []
        for p in B.NETS[name]:
            ref = p.split('.')[0]
            vt = [k for k, t in terms.items() if t['ref'] == ref and t['net'] == name]
            if vt:
                if vt[0] not in out:
                    out.append(vt[0])
            else:
                out.append(p)
        return out

    def route_net(self, name):
        nid = net_names.index(name)
        w = B.WIDTH.get(name, B.DEFAULT_W)
        clr = B.HV_CLR if name in B.HV_NETS else B.CLR
        free, vfree = self.free_maps(nid, w, clr)
        pins = self.route_terms(name)
        own = {}
        for p in pins:
            for st in self.pad_states(p):
                own[st] = p
        tree = set(self.pad_states(pins[0]))
        remaining = {p: self.pad_states(p) for p in pins[1:]}
        while remaining:
            targets = {st: p for p, sts in remaining.items() for st in sts}
            path = self.dijkstra(tree, targets, free, vfree, own)
            if path is None:
                self.failed.append((name, list(remaining)))
                return False
            hit = targets[path[-1]]
            del remaining[hit]
            self.commit(path, nid, name, w, own)
            tree.update(path)
            tree.update(self.pad_states(hit))
            for a, b in zip(path, path[1:]):
                if a[0] != b[0]:
                    tree.add((0, a[1], a[2])); tree.add((1, a[1], a[2]))
        return True

    DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

    def dijkstra(self, sources, targets, free, vfree, own, max_d=1e18):
        INF = 1e18
        dist, prev, pdir, h = {}, {}, {}, []
        for s in sources:
            dist[s] = 0.0; pdir[s] = -1; heapq.heappush(h, (0.0, s))
        layer_cost = (1.0, 2.5)
        VIA_COST = 8.0
        while h:
            d, s = heapq.heappop(h)
            if d > dist.get(s, INF) or d > max_d:
                continue
            if s in targets and s not in sources:
                path = [s]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                return path[::-1]
            l, i, j = s
            fl = free[l]; dprev = pdir[s]
            for k, (di, dj) in enumerate(self.DIRS):
                ni, nj = i + di, j + dj
                if ni < 0 or nj < 0 or ni >= NI or nj >= NJ:
                    continue
                ns = (l, ni, nj)
                if not (fl[2 * ni, 2 * nj] or ns in own):
                    continue
                if not (fl[2 * i + di, 2 * j + dj] or (s in own and ns in own and own[s] == own[ns])):
                    continue
                c = (1.4142 if (di and dj) else 1.0) * layer_cost[l]
                if dprev >= 0 and dprev != k:
                    turn = min((k - dprev) % 8, (dprev - k) % 8)
                    c += (0.4, 1.2, 6.0, 20.0)[turn - 1]
                nd = d + c
                if nd < dist.get(ns, INF):
                    dist[ns] = nd; prev[ns] = s; pdir[ns] = k
                    heapq.heappush(h, (nd, ns))
            ns = (1 - l, i, j)
            via_ok = vfree[i, j] and (s not in own or allpads[own[s]]['drill'])
            th_own = s in own and ns in own and allpads[own[s]]['drill']
            if via_ok or th_own:
                nd = d + (0.5 if th_own else VIA_COST)
                if nd < dist.get(ns, INF):
                    dist[ns] = nd; prev[ns] = s; pdir[ns] = -1
                    heapq.heappush(h, (nd, ns))
        return None

    def commit(self, path, nid, name, w, own):
        runs, cur = [], [path[0]]
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]:
                runs.append(cur); cur = [b]
                th = a in own and allpads[own[a]]['drill']
                if not th:
                    x, y = self.node_xy(a[1], a[2])
                    self.vias.append(dict(net=name, x=x, y=y))
                    for l in (0, 1):
                        paint_circle(self.L[l], x, y, VIA_D / 2, nid)
            else:
                cur.append(b)
        runs.append(cur)
        for run in runs:
            if len(run) < 2:
                continue
            pts = [run[0]]
            for k in range(1, len(run) - 1):
                a, b, c = pts[-1], run[k], run[k + 1]
                d1 = (b[1] - a[1], b[2] - a[2]); d2 = (c[1] - b[1], c[2] - b[2])
                if d1[0] * d2[1] - d1[1] * d2[0] != 0 or (d1[0] * d2[0] + d1[1] * d2[1]) <= 0:
                    pts.append(b)
            pts.append(run[-1])
            l = run[0][0]
            for a, b in zip(pts, pts[1:]):
                x0, y0 = self.node_xy(a[1], a[2]); x1, y1 = self.node_xy(b[1], b[2])
                self.segments.append(dict(net=name, layer=l, x0=x0, y0=y0, x1=x1, y1=y1, w=w))
                paint_seg(self.L[l], x0, y0, x1, y1, w, nid)

    def stitch_gnd(self):
        """every top-only GND pad (except ones with fixed vias / stubs) gets a track to a via into the bottom pour."""
        skip_refs_pads = {'U1.EP', 'J5.G1', 'J5.G2'}
        w = 0.4
        free, vfree = self.free_maps(GND_ID, w, B.CLR)
        n = 0
        for key in B.NETS['GND']:
            p = pads[key]
            if p['drill'] or key in skip_refs_pads:
                continue
            src = set(self.pad_states(key))
            own = {st: key for st in src}
            ci, cj = round(p['x'] / GRID), round(p['y'] / GRID)
            tg = {}
            for di in range(-12, 13):
                for dj in range(-12, 13):
                    i, j = ci + di, cj + dj
                    if 0 <= i < NI and 0 <= j < NJ and vfree[i, j] and (0, i, j) not in own:
                        tg[(1, i, j)] = key
            path = self.dijkstra(src, tg, free, vfree, own, max_d=40)
            if path is None:
                self.failed.append(('GND-stitch', [key])); print('  no GND stitch for', key); continue
            self.commit(path, GND_ID, 'GND', w, own)
            n += 1
            free, vfree = self.free_maps(GND_ID, w, B.CLR)
        print('GND stitches:', n)


def net_order():
    names = [n for n in B.NETS if n != 'GND']
    def span(n):
        pl = [allpads[p] for p in B.NETS[n]]
        xs_ = [p['x'] for p in pl]; ys_ = [p['y'] for p in pl]
        return (max(xs_) - min(xs_)) + (max(ys_) - min(ys_))
    first = ['USB_DP', 'USB_DM', 'CC1', 'CC2'] + sorted(B.MAINS_NETS) + ['VBAT_IN', 'VBAT_F', 'VBAT_P', '+5R', 'VBUS', '+5V', '+3V3']
    rest = sorted([n for n in names if n not in first], key=span)
    return first + rest


if __name__ == '__main__':
    order = net_order()
    t0 = time.time()
    for attempt in range(10):
        rt = Router()
        for n in order:
            rt.route_net(n)
        failed = [f[0] for f in rt.failed]
        print(f'attempt {attempt}: failed {failed}  ({time.time()-t0:.0f}s)', flush=True)
        if not failed:
            break
        order = failed + [n for n in order if n not in failed]
    rt.stitch_gnd()
    print('order:', order)
    print('total', round(time.time() - t0, 1), 's; failed:', rt.failed)
    json.dump(dict(segments=rt.segments, vias=rt.vias + B.fvias_world(), failed=rt.failed, order=order), open('routes.json', 'w'), indent=0)
