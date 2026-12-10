"""Wiring diagrams for the Gen Auto-Start Controller (PNG, for the build guide)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle, Polygon, Arc

INK = '#1f2328'; MUTED = '#5c6670'; PAPER = '#ffffff'; PANEL = '#f3f4f6'; LINE = '#c9ced4'
RED = '#d62f2f'; BLK = '#22262a'; WHT = '#f7f7f7'; GRN = '#2e9a4b'; GRY = '#8a929a'; YEL = '#e0a800'
BLU = '#2f6fd6'; ORG = '#e9761b'; PUR = '#7a4fd0'; BRN = '#8a5a2b'; MAINS = '#d62f2f'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11})


def fig(w, h):
    f = plt.figure(figsize=(w / 100, h / 100), dpi=100)
    ax = f.add_axes([0, 0, 1, 1]); ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis('off')
    f.patch.set_facecolor(PAPER)
    return f, ax


def box(ax, x, y, w, h, title, sub=None, fc=PANEL, ec=INK, tc=INK, lw=1.6, r=8, title_y=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f'round,pad=0,rounding_size={r}', fc=fc, ec=ec, lw=lw))
    ax.text(x + 12, title_y or (y + 22), title, fontsize=14, fontweight='bold', color=tc, va='center')
    if sub:
        ax.text(x + 12, (title_y or (y + 22)) + 22, sub, fontsize=10.5, color=MUTED, va='center')


def term(ax, x, y, label, side='l', w=86, col=INK, fs=10.5, fill='#ffffff'):
    """terminal tab; returns the wire attach point."""
    ax.add_patch(Rectangle((x - w / 2, y - 12), w, 24, fc=fill, ec=col, lw=1.3))
    ax.text(x, y, label, ha='center', va='center', fontsize=fs, color=col, fontweight='bold')
    return {'l': (x - w / 2, y), 'r': (x + w / 2, y), 't': (x, y - 12), 'b': (x, y + 12)}[side]


def wire(ax, pts, col, lw=3.2, outline=False, ls='-', z=3):
    xs, ys = zip(*pts)
    if outline or col in (WHT,):
        ax.plot(xs, ys, color=INK, lw=lw + 2.2, solid_capstyle='round', solid_joinstyle='round', zorder=z, ls=ls)
    ax.plot(xs, ys, color=col, lw=lw, solid_capstyle='round', solid_joinstyle='round', zorder=z + 0.1, ls=ls)


def fuse(ax, x, y, label, vertical=False):
    if vertical:
        ax.add_patch(FancyBboxPatch((x - 11, y - 26), 22, 52, boxstyle='round,pad=0,rounding_size=6', fc='#fff4d6', ec=INK, lw=1.4, zorder=5))
        ax.plot([x, x], [y - 14, y + 14], color=INK, lw=1.2, zorder=6)
        ax.text(x + 18, y, label, va='center', fontsize=10, color=INK, fontweight='bold', zorder=6)
    else:
        ax.add_patch(FancyBboxPatch((x - 26, y - 11), 52, 22, boxstyle='round,pad=0,rounding_size=6', fc='#fff4d6', ec=INK, lw=1.4, zorder=5))
        ax.plot([x - 14, x + 14], [y, y], color=INK, lw=1.2, zorder=6)
        ax.text(x, y - 20, label, ha='center', fontsize=10, color=INK, fontweight='bold', zorder=6)


def note(ax, x, y, s, fs=10.5, col=MUTED, ha='left', w=None, **kw):
    ax.text(x, y, s, fontsize=fs, color=col, ha=ha, va='top', linespacing=1.35, **kw)


def badge(ax, x, y, n):
    ax.add_patch(Circle((x, y), 13, fc=ORG, ec='none', zorder=8))
    ax.text(x, y, str(n), ha='center', va='center', color='white', fontsize=11, fontweight='bold', zorder=9)


# =============================================================================== 1. system wiring
def dot(ax, x, y, c=INK):
    ax.add_patch(Circle((x, y), 6, fc=c, ec=INK, lw=1, zorder=7))


def system():
    W, H = 1600, 1060
    f, ax = fig(W, H)
    ax.text(30, 38, 'System wiring', fontsize=22, fontweight='bold', color=INK)
    ax.text(30, 68, 'Thick lines: power wiring you already have. Thin lines: the three cables you add for the controller (numbered). Dots are connections; plain crossings are not.',
            fontsize=11.5, color=MUTED)
    # ---------------- generator (left)
    box(ax, 40, 110, 320, 280, 'Predator 5000', 'inverter generator with remote start')
    ax.add_patch(FancyBboxPatch((60, 190), 170, 70, boxstyle='round,pad=0,rounding_size=6', fc='#ffffff', ec=INK, lw=1.2))
    ax.text(145, 213, 'Remote receiver', ha='center', fontsize=10.5, fontweight='bold', color=INK)
    ax.text(145, 238, '433.92 MHz', ha='center', fontsize=10, color=MUTED)
    for r in (22, 36, 50):
        ax.add_patch(Arc((145, 300), r * 2, r * 2, theta1=200, theta2=340, color=BLU, lw=2))
    ax.text(60, 345, 'Radio only: no wires to the\ngenerator for starting/stopping', fontsize=10, color=BLU, va='top')
    # ---------------- inverter (centre)
    ix0, ix1 = 560, 1100
    box(ax, ix0, 110, ix1 - ix0, 330, 'SunGold SP6548 inverter', '48 V, 120/240 V split phase')
    ac_y = {'L1': 195, 'L2': 235, 'N': 275, 'G': 315}
    for n, y in ac_y.items():
        term(ax, ix0 + 36, y, n, 'l', w=56, col=MAINS if n in ('L1', 'L2') else INK)
    ax.text(ix0 + 74, 255, 'AC INPUT\n(generator)', fontsize=10, color=MUTED, fontweight='bold', va='center')
    bt = {'+': 330, '−': 390}
    for n, y in bt.items():
        term(ax, ix1 - 36, y, n, 'r', w=56, col=RED if n == '+' else INK)
    ax.text(ix1 - 74, 360, 'BATTERY', fontsize=10, color=MUTED, fontweight='bold', va='center', ha='right')
    dcx = {'NO': 820, 'C': 890, 'NC': 960}
    for n, x in dcx.items():
        term(ax, x, 428, n, 'b', w=58, col=GRY if n == 'NC' else INK)
    ax.text(620, 428, 'DRY CONTACT', fontsize=10, color=MUTED, fontweight='bold', va='center')
    # ---------------- battery (bottom right)
    box(ax, 1260, 610, 300, 280, 'Battery bank', '48 V nominal')
    for i in range(4):
        ax.add_patch(Rectangle((1330 + i * 55, 712), 44, 90, fc='#e6e8eb', ec=INK, lw=1.2))
        ax.text(1352 + i * 55, 757, '12 V', ha='center', fontsize=9, color=MUTED)
    term(ax, 1260 + 30, 712, '+', 'l', w=40, col=RED); term(ax, 1260 + 30, 830, '−', 'l', w=40)
    bus_n = term(ax, 1330, 878, 'BUS −', 'b', w=70); bus_p = term(ax, 1430, 878, 'BUS +', 'b', w=70, col=RED)
    # heavy: battery <-> inverter
    wire(ax, [(ix1, bt['+']), (1215, bt['+']), (1215, 712), (1270, 712)], RED, lw=6)
    wire(ax, [(ix1, bt['−']), (1195, bt['−']), (1195, 830), (1270, 830)], BLK, lw=6)
    # heavy: generator -> inverter AC input (four conductors)
    gcol = {'L1': MAINS, 'L2': MAINS, 'N': WHT, 'G': GRN}
    for n, y in ac_y.items():
        wire(ax, [(360, y), (ix0 + 8, y)], gcol[n], lw=4.5)
    ax.text(372, 140, 'Generator cable\n(existing)', fontsize=10, color=MUTED, va='top')
    # ---------------- controller (bottom centre)
    cx0, cx1, cy0, cy1 = 470, 1090, 580, 900
    box(ax, cx0, cy0, cx1 - cx0, cy1 - cy0, 'Gen Auto-Start controller', 'ESP32-S3 module + CC1101 radio. Cables enter through the gland plate (bottom).', fc='#eef4ff', ec=BLU)
    ax.add_patch(Rectangle((cx0 + 20, 700), 190, 150, fc='#fdecec', ec=MAINS, lw=1.4, ls='--'))
    ax.text(cx0 + 30, 718, 'MAINS ZONE', fontsize=9.5, color=MAINS, fontweight='bold')
    tL = term(ax, 525, 800, 'AC L', 'b', w=62, col=MAINS); tN = term(ax, 595, 800, 'AC N', 'b', w=62, col=MAINS)
    ax.text(560, 760, 'J14', ha='center', fontsize=11, fontweight='bold', color=MAINS)
    tP = term(ax, 700, 800, 'BAT+', 'b', w=62, col=RED); tM = term(ax, 770, 800, 'BAT−', 'b', w=62)
    ax.text(735, 760, 'J1', ha='center', fontsize=11, fontweight='bold')
    tA = term(ax, 930, 800, 'DRY', 'b', w=56); tB = term(ax, 995, 800, 'DRY', 'b', w=56)
    ax.text(962, 760, 'J2', ha='center', fontsize=11, fontweight='bold')
    ax.add_patch(Rectangle((cx0, 880), cx1 - cx0, 20, fc='#f3c27a', ec=INK, lw=1.2))
    for gx in (560, 735, 962):
        ax.add_patch(FancyBboxPatch((gx - 48, 876), 96, 28, boxstyle='round,pad=0,rounding_size=8', fc='#3a3f44', ec=INK, lw=1, zorder=2))
    # antenna
    ax.plot([845, 845], [900, 948], color=INK, lw=4, zorder=4); ax.add_patch(Circle((845, 900), 6, fc='#c9a227', ec=INK, zorder=5))
    for r in (18, 30):
        ax.add_patch(Arc((845, 930), r * 2, r * 2, theta1=150, theta2=210, color=BLU, lw=2))
    ax.text(855, 935, 'antenna', fontsize=10, color=BLU, va='center')
    # ---------------- 1: AC sense tap
    dot(ax, 455, ac_y['L1']); dot(ax, 440, ac_y['N'])
    wire(ax, [(455, ac_y['L1']), (455, 920), (525, 920), (525, 812)], BLK, lw=3)
    wire(ax, [(440, ac_y['N']), (440, 935), (595, 935), (595, 812)], WHT, lw=3)
    fuse(ax, 455, 520, '2 A', vertical=True)
    badge(ax, 410, 470, 1)
    note(ax, 40, 440, 'AC sense\nTap L1 and N where the generator\ncable lands on the inverter.\n2 A fuse in L1, 18 AWG 300 V,\nthrough the AC SENSE gland to J14.\nL1–N is 120 V.', fs=10.5, col=INK)
    # ---------------- 2: controller power
    wire(ax, [(bus_p[0], bus_p[1]), (bus_p[0], 990), (700, 990), (700, 812)], RED, lw=3)
    wire(ax, [(bus_n[0], bus_n[1]), (bus_n[0], 970), (770, 970), (770, 812)], BLK, lw=3)
    fuse(ax, 1430, 935, '2 A', vertical=True)
    badge(ax, 1480, 990, 2)
    note(ax, 1260, 1000, 'Controller power: 12–60 V DC,\n2 A fuse at the battery, 18–22 AWG', fs=10.5, col=INK)
    # ---------------- 3: dry contact
    wire(ax, [(dcx['NO'], 440), (dcx['NO'], 515), (1120, 515), (1120, 935), (995, 935), (995, 812)], GRY, lw=3)
    wire(ax, [(dcx['C'], 440), (dcx['C'], 500), (1135, 500), (1135, 950), (930, 950), (930, 812)], GRY, lw=3)
    badge(ax, 1160, 560, 3)
    note(ax, 1240, 440, 'Dry contact\nNO and C to J2, either way round.\nTwisted pair, 22–24 AWG.\nThe controller puts 5 V / 8 mA on it.', fs=10.5, col=INK)
    # legend
    lx, ly = 40, 770
    ax.text(lx, ly, 'Colours', fontsize=11, fontweight='bold', color=INK)
    for i, (c, t) in enumerate([(MAINS, 'generator hot (L1, L2)'), (WHT, 'neutral (N)'), (GRN, 'ground'), (BLK, 'AC-sense L1 lead / battery −'), (RED, 'battery +'), (GRY, 'dry-contact pair')]):
        wire(ax, [(lx, ly + 26 + i * 23), (lx + 40, ly + 26 + i * 23)], c, lw=4)
        ax.text(lx + 52, ly + 26 + i * 23, t, va='center', fontsize=10.5, color=INK)
    f.savefig('wiring_system.png', dpi=100, facecolor=PAPER)
    plt.close(f)


# =============================================================================== 2. controller field terminals
def terminals():
    W, H = 1600, 900
    f, ax = fig(W, H)
    ax.text(30, 38, 'Controller connections', fontsize=22, fontweight='bold', color=INK)
    ax.text(30, 68, 'Inside the box, looking down at the board. Each cable enters through the gland below its terminal. Not to scale.',
            fontsize=11.5, color=MUTED)
    bx, by, bw, bh = 50, 105, 1060, 470
    ax.add_patch(FancyBboxPatch((bx, by), bw, bh, boxstyle='round,pad=0,rounding_size=10', fc='#1f5c38', ec=INK, lw=1.6))
    ax.text(bx + 20, by + 30, 'PCB, top side', color='white', fontsize=13, fontweight='bold', va='center')
    ax.add_patch(Rectangle((bx + 420, by + 110), 560, 150, fc='#14402a', ec='#bcd6c4', lw=1.2))
    ax.text(bx + 700, by + 185, 'ESP32-S3 module + OLED, knob, button (front side)', ha='center', color='#e8f0ea', fontsize=11)
    ax.add_patch(Rectangle((bx + 20, by + 230), 280, 225, fc='#2a6b45', ec='#ffffff', lw=1.4, ls='--'))
    ax.text(bx + 34, by + 252, 'MAINS ZONE', color='#ffd6d6', fontsize=10, fontweight='bold')
    ax.text(bx + 34, by + 274, 'dashed line on the board:\nJ14, R20–R23, U5 input', color='#e8f0ea', fontsize=9.5, va='top')

    def tblock(x, ref, pins, cols):
        ty = by + 395
        ax.add_patch(Rectangle((x - 62, ty), 124, 62, fc='#2b8a4c', ec='white', lw=1.2))
        pts = []
        for i, (p, c) in enumerate(zip(pins, cols)):
            px = x - 30 + i * 60
            ax.add_patch(Rectangle((px - 20, ty + 12), 40, 40, fc='#e9edf0', ec=INK, lw=1))
            ax.add_patch(Circle((px, ty + 32), 10, fc='#9aa3ab', ec=INK, lw=1))
            ax.text(px, ty - 12, p, ha='center', fontsize=10.5, color='white', fontweight='bold')
            pts.append((px, ty + 62))
        ax.text(x, ty - 40, ref, ha='center', fontsize=13, color='white', fontweight='bold')
        return pts
    xs = {'J14': bx + 160, 'J1': bx + 470, 'J2': bx + 900}
    p14 = tblock(xs['J14'], 'J14', ['AC L', 'AC N'], [MAINS, MAINS])
    p1 = tblock(xs['J1'], 'J1', ['BAT+', 'BAT−'], [RED, INK])
    p2 = tblock(xs['J2'], 'J2', ['DRY', 'DRY'], [INK, INK])
    gy = 640
    ax.add_patch(Rectangle((bx - 10, gy), bw + 20, 46, fc='#f3c27a', ec=INK, lw=1.4))
    ax.text(bx + bw + 20, gy + 23, 'gland plate', va='center', fontsize=10.5, color=MUTED)
    for name, key in (('AC SENSE', 'J14'), ('BATT', 'J1'), ('DRY', 'J2')):
        gxx = xs[key]
        ax.add_patch(Circle((gxx, gy + 23), 21, fc='#33383d', ec=INK))
        ax.add_patch(Circle((gxx, gy + 23), 9, fc='#7b838b', ec=INK))
        ax.text(gxx + 30, gy + 36, name, fontsize=11, fontweight='bold', color=INK, va='center')
    ax.add_patch(Circle((bx + 685, gy + 23), 9, fc='#c9a227', ec=INK)); ax.text(bx + 700, gy + 36, 'ANTENNA (SMA)', fontsize=10.5, color=INK, fontweight='bold', va='center')
    for pts, cs, key in ((p14, (BLK, WHT), 'J14'), (p1, (RED, BLK), 'J1'), (p2, (GRY, GRY), 'J2')):
        gxx = xs[key]
        for (px, py), c, d in zip(pts, cs, (-5, 5)):
            wire(ax, [(px, py - 30), (px, 600), (gxx + d, 625), (gxx + d, gy + 120)], c, lw=4)
    cy0 = 780
    note(ax, xs['J14'] - 110, cy0, 'AC SENSE  (mains, 120 V)\nL1 (black) → AC L via the 2 A fuse\nN (white) → AC N\n18 AWG, 300 V rated', fs=10.5, col=INK)
    note(ax, xs['J1'] - 110, cy0, 'BATT  (12–60 V DC)\n+ (red) → BAT+ via the 2 A fuse\n− (black) → BAT−\n18–22 AWG', fs=10.5, col=INK)
    note(ax, xs['J2'] - 150, cy0, 'DRY  (SP6548 NO and C)\nEither wire to either DRY terminal.\nNever connect to a powered circuit.\n22–24 AWG twisted pair', fs=10.5, col=INK)
    rx = bx + bw + 60
    ax.text(rx, 130, 'Before closing the lid', fontsize=13, fontweight='bold', color=INK)
    items = ['Generator off and inverter AC input\nisolated while wiring J14.', 'Strip 8 mm; ferrules recommended.\nTug-test every screw terminal.',
             'AC pair runs straight from its gland\nto J14, cable-tied away from the\nlow-voltage side.', 'Glands tightened on the cable\njacket, not on single wires.',
             'All JST XH plugs clicked in and\nthe antenna pigtail on the radio module.', 'Lid closed and screwed down before\nthe AC sense and battery are live.']
    yy = 165
    for t in items:
        ax.add_patch(Rectangle((rx, yy + 2), 13, 13, fc='white', ec=INK, lw=1.2))
        ax.text(rx + 24, yy, t, fontsize=10.5, color=INK, va='top', linespacing=1.3)
        yy += 34 + 18 * t.count('\n') + 10
    f.savefig('wiring_terminals.png', dpi=100, facecolor=PAPER)
    plt.close(f)


# =============================================================================== 3. lid harness
def harness():
    import os, harness_xh
    harness_xh.harness(2, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wiring_lid.png'))


if __name__ == '__main__':
    system(); terminals(); harness(); print('ok')
