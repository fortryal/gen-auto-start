"""Draw the schematic (multi-page PDF) with simple symbols; final pages = full netlist from board.py."""
import math
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle, Circle, Polygon, FancyBboxPatch
import board as B

LW = 1.2
FS = 8

class Sheet:
    def __init__(self, title):
        self.fig = plt.figure(figsize=(17, 11))
        self.ax = self.fig.add_axes([0.02, 0.02, 0.96, 0.92])
        self.ax.set_xlim(0, 170); self.ax.set_ylim(0, 105); self.ax.axis('off'); self.ax.set_aspect('equal')
        self.fig.suptitle(title, fontsize=15, fontweight='bold', x=0.02, ha='left')
        self.ax.add_patch(Rectangle((0, 0), 170, 105, fill=False, lw=1.5))
        self.ax.text(168, 1.5, 'Gen Auto-Start Controller PCB Rev A  |  ESP32-S3-WROOM-1 + CC1101  |  Predator 5000 + SunGold SP6548',
                     ha='right', fontsize=8, color='gray')

    def w(self, *pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        self.ax.plot(xs, ys, color='k', lw=LW, solid_capstyle='round')

    def dot(self, x, y):
        self.ax.add_patch(Circle((x, y), 0.55, color='k'))

    def t(self, x, y, s, ha='center', va='center', fs=FS, **kw):
        self.ax.text(x, y, s, ha=ha, va=va, fontsize=fs, **kw)

    def gnd(self, x, y):
        self.w((x, y), (x, y - 2))
        for k, hw in enumerate((2, 1.3, 0.6)):
            self.w((x - hw, y - 2 - k * 0.7), (x + hw, y - 2 - k * 0.7))

    def label(self, x, y, s, side='r', color='#1f4e9c'):
        ha = 'left' if side == 'r' else 'right'
        dx = 0.8 if side == 'r' else -0.8
        self.ax.text(x + dx, y, s, ha=ha, va='center', fontsize=FS, color=color, fontweight='bold',
                     bbox=dict(boxstyle='round,pad=0.2', fc='#eef3ff', ec=color, lw=0.8))

    def res(self, x, y, horiz, ref, val):
        # pins at (x,y) and (x+10,y) or (x,y)-(x,y-10)
        if horiz:
            self.w((x, y), (x + 2.5, y)); self.w((x + 7.5, y), (x + 10, y))
            self.ax.add_patch(Rectangle((x + 2.5, y - 1.1), 5, 2.2, fill=False, lw=LW))
            self.t(x + 5, y + 2.4, ref, fs=7.5); self.t(x + 5, y - 2.5, val, fs=7.5)
        else:
            self.w((x, y), (x, y - 2.5)); self.w((x, y - 7.5), (x, y - 10))
            self.ax.add_patch(Rectangle((x - 1.1, y - 7.5), 2.2, 5, fill=False, lw=LW))
            self.t(x + 1.8, y - 4, ref, ha='left', fs=7.5); self.t(x + 1.8, y - 6, val, ha='left', fs=7.5)

    def cap(self, x, y, ref, val, pol=False):
        # vertical, top pin (x,y), bottom (x,y-8)
        self.w((x, y), (x, y - 3.5)); self.w((x, y - 4.5), (x, y - 8))
        self.w((x - 2, y - 3.5), (x + 2, y - 3.5)); self.w((x - 2, y - 4.5), (x + 2, y - 4.5))
        if pol:
            self.t(x - 2.4, y - 2.6, '+', fs=8)
        self.t(x + 2.6, y - 2.8, ref, ha='left', fs=7.5); self.t(x + 2.6, y - 5.2, val, ha='left', fs=7.5)

    def diode(self, x, y, d, ref, val, kind='d'):
        """d: 'r','l','u','d' direction of conventional current (anode->cathode). Pin A at (x,y), K at +8."""
        vec = dict(r=(1, 0), l=(-1, 0), u=(0, 1), d=(0, -1))[d]
        px, py = -vec[1], vec[0]
        ax_, ay = x + vec[0] * 2.8, y + vec[1] * 2.8
        kx, ky = x + vec[0] * 5.2, y + vec[1] * 5.2
        self.w((x, y), (ax_, ay)); self.w((kx, ky), (x + vec[0] * 8, y + vec[1] * 8))
        tri = [(ax_ + px * 1.6, ay + py * 1.6), (ax_ - px * 1.6, ay - py * 1.6), (kx, ky)]
        self.ax.add_patch(Polygon(tri, closed=True, fill=kind != 'led', ec='k', fc='k' if kind != 'led' else 'w', lw=LW))
        self.w((kx + px * 1.6, ky + py * 1.6), (kx - px * 1.6, ky - py * 1.6))
        if kind == 'tvs':
            self.w((kx + px * 1.6, ky + py * 1.6), (kx + px * 1.6 + vec[0] * 0.8, ky + py * 1.6 + vec[1] * 0.8))
            self.w((kx - px * 1.6, ky - py * 1.6), (kx - px * 1.6 - vec[0] * 0.8, ky - py * 1.6 - vec[1] * 0.8))
        if kind == 'led':
            for o in (0, 1.2):
                bx, by = (ax_ + kx) / 2 + px * (2.2 + o) + vec[0] * o, (ay + ky) / 2 + py * (2.2 + o) + vec[1] * o
                self.ax.annotate('', xy=(bx + px * 1.5 + vec[0] * 0.6, by + py * 1.5 + vec[1] * 0.6), xytext=(bx, by),
                                 arrowprops=dict(arrowstyle='->', lw=0.8))
        lx, ly = (ax_ + kx) / 2 - px * 3.3, (ay + ky) / 2 - py * 3.3
        if d in ('u', 'd'):
            self.t(x + 2.6, y + vec[1] * 4 + 1, ref, ha='left', fs=7.5); self.t(x + 2.6, y + vec[1] * 4 - 1.2, val, ha='left', fs=7.5)
        else:
            self.t((ax_ + kx) / 2, y + 2.8, ref, fs=7.5); self.t((ax_ + kx) / 2, y - 2.8, val, fs=7.5)

    def box(self, x, y, w, h, ref, val, pins_l=(), pins_r=(), pins_t=(), pins_b=()):
        """pins: list of (label, number, net-ish) ; returns dict label->(x,y) of pin ends"""
        self.ax.add_patch(Rectangle((x, y), w, h, fill=True, fc='#fffbe8', ec='k', lw=LW))
        self.t(x + w / 2, y + h + 1.6, f'{ref}  {val}', fs=8, fontweight='bold')
        ends = {}
        def place(pins, side):
            n = len(pins)
            for k, (lab, num) in enumerate(pins):
                if side in 'lr':
                    py = y + h - (k + 1) * h / (n + 1)
                    if side == 'l':
                        self.w((x - 4, py), (x, py)); self.t(x + 0.8, py, lab, ha='left', fs=7)
                        self.t(x - 2, py + 1.0, str(num), fs=6, color='gray'); ends[lab] = (x - 4, py)
                    else:
                        self.w((x + w, py), (x + w + 4, py)); self.t(x + w - 0.8, py, lab, ha='right', fs=7)
                        self.t(x + w + 2, py + 1.0, str(num), fs=6, color='gray'); ends[lab] = (x + w + 4, py)
                else:
                    px = x + (k + 1) * w / (n + 1)
                    if side == 't':
                        self.w((px, y + h), (px, y + h + 4)); self.t(px, y + h - 1.2, lab, fs=7, rotation=90, va='top')
                        ends[lab] = (px, y + h + 4)
                    else:
                        self.w((px, y), (px, y - 4)); self.t(px, y + 1.2, lab, fs=7, rotation=90, va='bottom')
                        ends[lab] = (px, y - 4)
        place(pins_l, 'l'); place(pins_r, 'r'); place(pins_t, 't'); place(pins_b, 'b')
        return ends

    def term(self, x, y, ref, labels, side='l'):
        """screw terminal, pins stacked downward from (x,y); returns pin positions (wire end)"""
        n = len(labels)
        self.ax.add_patch(Rectangle((x - 3, y - (n - 1) * 5 - 2.5), 3, (n - 1) * 5 + 5, fill=True, fc='#e8f4e8', ec='k', lw=LW))
        self.t(x - 1.5, y + 4, ref, fs=8, fontweight='bold')
        ends = []
        for k, lab in enumerate(labels):
            py = y - k * 5
            self.ax.add_patch(Circle((x - 1.5, py), 0.9, fill=False, lw=0.8))
            self.w((x, py), (x + 3, py)); self.t(x - 4, py, f'{k+1} {lab}', ha='right', fs=7.5)
            ends.append((x + 3, py))
        return ends

    def note(self, x, y, s, fs=7.5):
        self.ax.text(x, y, s, ha='left', va='top', fontsize=fs, color='#444',
                     bbox=dict(boxstyle='round,pad=0.4', fc='#f7f7f7', ec='#bbb', lw=0.6))

    def pico_stub(self, x, y, pin, side='r'):
        self.label(x, y, pin, side=side, color='#8a2be2')


