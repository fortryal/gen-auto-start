"""Tiny 2.5D solid modeller: polygons with holes -> triangulated prisms -> STL. Validates watertightness."""
import math, struct
import numpy as np


def area(poly):
    a = 0.0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2


def ccw(poly):
    return poly if area(poly) > 0 else poly[::-1]


def cw(poly):
    return poly if area(poly) < 0 else poly[::-1]


def circle(cx, cy, r, n=None):
    n = n or max(24, int(2 * math.pi * r / 0.6))
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def rrect(x0, y0, x1, y1, r, n=8):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


# ------------------------------------------------------------------ earcut with hole bridging
def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _pt_in_tri(p, a, b, c):
    d1, d2, d3 = _cross(a, b, p), _cross(b, c, p), _cross(c, a, p)
    return d1 >= -1e-12 and d2 >= -1e-12 and d3 >= -1e-12


def _seg_intersect(p1, p2, p3, p4):
    d1, d2 = _cross(p3, p4, p1), _cross(p3, p4, p2)
    d3, d4 = _cross(p1, p2, p3), _cross(p1, p2, p4)
    return (d1 * d2 < -1e-12) and (d3 * d4 < -1e-12)


def eliminate_holes(outer, holes):
    """outer CCW, holes CW (lists of points). returns single polygon (list of indices into pts) and pts."""
    pts = list(outer)
    ring = list(range(len(outer)))
    holes = sorted(holes, key=lambda h: -max(p[0] for p in h))
    for h in holes:
        base = len(pts)
        pts.extend(h)
        hi = max(range(len(h)), key=lambda i: (h[i][0], -h[i][1]))
        M = h[hi]
        # candidate ring vertices visible from M, choose nearest with no edge crossing
        best = None
        fallback = None
        order = sorted(range(len(ring)), key=lambda k: (pts[ring[k]][0] - M[0]) ** 2 + (pts[ring[k]][1] - M[1]) ** 2)
        allsegs = [(pts[ring[k]], pts[ring[(k + 1) % len(ring)]]) for k in range(len(ring))]
        hsegs = []
        for hh in holes:
            for k in range(len(hh)):
                hsegs.append((hh[k], hh[(k + 1) % len(hh)]))
        for k in order:
            P = pts[ring[k]]
            if P[0] < M[0] - 1e-9 and False:
                continue
            ok = True
            for a, b in allsegs + hsegs:
                if a == P or b == P or a == M or b == M:
                    continue
                if _seg_intersect(M, P, a, b):
                    ok = False; break
            if ok:
                # also bridge must go into the interior at P: check P's wedge
                kp, kn = ring[(k - 1) % len(ring)], ring[(k + 1) % len(ring)]
                A, B, C = pts[kp], P, pts[kn]
                if A == B or B == C or abs(_cross(A, B, C)) < 1e-12:
                    inside = True
                elif _cross(A, B, C) >= 0:   # convex vertex: M must be inside wedge
                    inside = _cross(A, B, M) > 0 and _cross(B, C, M) > 0
                else:
                    inside = not (_cross(A, B, M) <= 0 and _cross(B, C, M) <= 0)
                if inside:
                    best = k; break
                if fallback is None:
                    fallback = k
        if best is None:
            best = fallback
        assert best is not None, 'no bridge'
        hidx = [base + ((hi + j) % len(h)) for j in range(len(h))] + [base + hi]
        ring = ring[:best + 1] + hidx + [ring[best]] + ring[best + 1:]
    return pts, ring


def earcut(outer, holes=()):
    outer = ccw(list(outer))
    holes = [cw(list(h)) for h in holes]
    pts, ring = eliminate_holes(outer, holes)
    tris = []
    idx = list(ring)
    guard = 0
    while len(idx) > 3:
        guard += 1
        if guard > 100000:
            raise RuntimeError('earcut stuck')
        n = len(idx)
        found = False
        for i in range(n):
            a, b, c = idx[(i - 1) % n], idx[i], idx[(i + 1) % n]
            A, Bp, Cp = pts[a], pts[b], pts[c]
            cr = _cross(A, Bp, Cp)
            if cr <= 1e-12:
                if abs(cr) <= 1e-12 and (A == Cp or True) and n > 3 and _collinear_spike(A, Bp, Cp):
                    pass
                continue
            ear = True
            for j in idx:
                if j in (a, b, c):
                    continue
                P = pts[j]
                if P == A or P == Bp or P == Cp:
                    continue
                if _pt_in_tri(P, A, Bp, Cp):
                    ear = False; break
            if ear:
                tris.append((a, b, c))
                idx.pop(i)
                found = True
                break
        if not found:
            # remove a degenerate (collinear) vertex
            for i in range(n):
                a, b, c = idx[(i - 1) % n], idx[i], idx[(i + 1) % n]
                if abs(_cross(pts[a], pts[b], pts[c])) <= 1e-9:
                    idx.pop(i); found = True; break
        if not found:
            raise RuntimeError('earcut failed with %d verts left' % n)
    tris.append(tuple(idx))
    return pts, tris


def _collinear_spike(a, b, c):
    return False


# ------------------------------------------------------------------ prism
class Mesh:
    def __init__(self):
        self.tris = []    # list of (v0,v1,v2) xyz tuples
        self.shells = []

    def prism(self, outer, holes, z0, z1):
        outer = ccw(list(outer)); holes = [cw(list(h)) for h in holes]
        pts, tris = earcut(outer, holes)
        start = len(self.tris)
        for (a, b, c) in tris:
            A, Bp, Cp = pts[a], pts[b], pts[c]
            if abs(_cross(A, Bp, Cp)) < 1e-12:
                continue
            self.tris.append(((*A, z1), (*Bp, z1), (*Cp, z1)))        # top, CCW seen from +z
            self.tris.append(((*A, z0), (*Cp, z0), (*Bp, z0)))        # bottom
        for loop in [outer] + holes:
            for p, q in zip(loop, loop[1:] + loop[:1]):
                self.tris.append(((*p, z0), (*q, z0), (*q, z1)))
                self.tris.append(((*p, z0), (*q, z1), (*p, z1)))
        self.shells.append((start, len(self.tris)))

    def transform(self, f):
        self.tris = [tuple(f(v) for v in t) for t in self.tris]

    def check(self):
        """every shell closed: each undirected edge used exactly twice, with opposite directions."""
        problems = 0
        vol = 0.0
        for (s, e) in self.shells:
            edges = {}
            for t in self.tris[s:e]:
                key = [tuple(round(c, 6) for c in v) for v in t]
                for i in range(3):
                    a, b = key[i], key[(i + 1) % 3]
                    edges[(a, b)] = edges.get((a, b), 0) + 1
            for (a, b), n in edges.items():
                if n != 1 or edges.get((b, a), 0) != 1:
                    problems += 1
            for t in self.tris[s:e]:
                v0, v1, v2 = map(np.array, t)
                vol += np.dot(v0, np.cross(v1, v2)) / 6
        return problems, vol

    def save(self, fn, name='part'):
        with open(fn, 'wb') as f:
            f.write(name.encode().ljust(80, b' ')[:80])
            f.write(struct.pack('<I', len(self.tris)))
            for t in self.tris:
                v0, v1, v2 = map(np.array, t)
                n = np.cross(v1 - v0, v2 - v0); ln = np.linalg.norm(n)
                n = n / ln if ln else n
                f.write(struct.pack('<12fH', *n, *v0, *v1, *v2, 0))
