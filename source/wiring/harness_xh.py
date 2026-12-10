"""Lid harness diagram (JST XH leads) for PCB Rev A (ver=2; ver=1 = an early prototype layout)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

INK = '#1f2328'; MUTED = '#5c6670'; PAPER = '#ffffff'
RED = '#d62f2f'; BLK = '#22262a'; GRN = '#2e9a4b'; YEL = '#e0a800'; BLU = '#2f6fd6'; ORG = '#e9761b'; PUR = '#7a4fd0'; BRN = '#8a5a2b'; GRY = '#8a929a'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11})
SIG = {'GND': BLK, 'VCC': RED, '+': RED, 'SCL': YEL, 'SDA': BLU, 'CLK': GRN, 'DT': PUR, 'A': GRN, 'B': PUR, 'SW': ORG, 'BTN': ORG,
       'GD0': GRN, 'CSN': ORG, 'SCK': YEL, 'SI': BLU, 'SO': PUR, 'GD2': BRN, 'PWR': GRN, 'RUN': GRN, 'FLT': RED, '+5V': RED}


def harness(ver, out):
    W, H = 1640, 1000
    f = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = f.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis('off'); f.patch.set_facecolor(PAPER)
    ax.text(30, 38, 'Lid harness', fontsize=22, fontweight='bold', color=INK)
    ax.text(30, 68, 'Pre-wired JST XH 2.5 mm leads: the plug clicks into the socket on the board (it only fits one way); the bare wires are soldered to the part on the lid',
            fontsize=11.2, color=MUTED)
    ax.text(30, 88, 'and covered with heat-shrink. Unclip the plugs to take the lid off. Match the printed labels, not the positions.', fontsize=11.2, color=MUTED)
    if ver == 1:
        heads = [('J11  CC1101', ['GND', 'VCC', 'GD0', 'CSN', 'SCK', 'SI', 'SO', 'GD2']), ('J8  OLED', ['GND', 'VCC', 'SCL', 'SDA']),
                 ('J9  ENCODER', ['CLK', 'DT', 'SW', '+', 'GND']), ('J12  BTN', ['BTN', 'GND'])]
    else:
        heads = [('J8  OLED', ['GND', 'VCC', 'SCL', 'SDA']),
                 ('J9  ENCODER', ['A', 'B', 'SW', '+', 'GND']), ('J12  BACK', ['BTN', 'GND']), ('J13  LEDS', ['+5V', 'PWR', 'RUN', 'FLT'])]
    by = 150
    ax.add_patch(FancyBboxPatch((30, by), W - 60, 130, boxstyle='round,pad=0,rounding_size=10', fc='#1f5c38', ec=INK, lw=1.6))
    ax.text(30, by - 12, 'Board: JST XH sockets, labels as printed on the silkscreen', color=MUTED, fontsize=10.5)
    pitch = 52
    gap = 150 if ver == 2 else 110
    total = sum((len(p) - 1) * pitch + 50 for _, p in heads) + gap * (len(heads) - 1)
    x = (W - total) / 2 + 25
    hp, centers = {}, []
    for name, pins in heads:
        wdt = (len(pins) - 1) * pitch
        ax.text(x + wdt / 2, by + 20, name, ha='center', color='white', fontsize=12, fontweight='bold')
        ax.add_patch(FancyBboxPatch((x - 24, by + 56), wdt + 48, 50, boxstyle='round,pad=0,rounding_size=3', fc='#f2efe4', ec='#999', lw=1.2))
        ax.add_patch(Rectangle((x - 24, by + 98), wdt + 48, 8, fc='#d8d3c2', ec='none'))
        for i, p in enumerate(pins):
            px = x + i * pitch
            ax.add_patch(Rectangle((px - 6, by + 72), 12, 12, fc='#d9b65c', ec='none'))
            ax.text(px, by + 44, p, ha='center', fontsize=9.5, color='#ffffff')
            hp[(name, p)] = (px, by + 106)
        centers.append(x + wdt / 2)
        x += wdt + 50 + gap

    def module(cx, y, w, h, title, sub, pins):
        x0 = cx - w / 2
        ax.add_patch(FancyBboxPatch((x0, y), w, h, boxstyle='round,pad=0,rounding_size=8', fc='#ffffff', ec=INK, lw=1.6))
        ax.text(x0 + 12, y + 52, title, fontsize=13, fontweight='bold', color=INK, va='center')
        ax.text(x0 + 12, y + 74, sub, fontsize=10, color=MUTED, va='center')
        pts = {}
        n = len(pins)
        for i, (lab, sig) in enumerate(pins):
            px = x0 + 26 + i * (w - 52) / max(1, n - 1) if n > 1 else cx
            ax.add_patch(Rectangle((px - 6, y - 6), 12, 12, fc='#d9b65c', ec=INK, lw=0.8))
            ax.text(px, y + 20, lab, ha='center', fontsize=9, color=INK, fontweight='bold')
            pts[sig] = (px, y - 6)
        return pts

    my = 560
    if ver == 1:
        mods = [module(centers[0], my, 470, 210, 'CC1101 433 MHz', 'module, lid underside (foam tape)',
                       [('GND', 'GND'), ('VCC', 'VCC'), ('GDO0', 'GD0'), ('CSN', 'CSN'), ('SCK', 'SCK'), ('MOSI', 'SI'), ('MISO', 'SO'), ('GDO2', 'GD2')]),
                module(centers[1], my, 250, 210, 'OLED 1.3"', 'SH1106 I2C', [('GND', 'GND'), ('VCC', 'VCC'), ('SCL', 'SCL'), ('SDA', 'SDA')]),
                module(centers[2], my, 300, 210, 'KY-040 encoder', 'knob through the lid', [('CLK', 'CLK'), ('DT', 'DT'), ('SW', 'SW'), ('+', '+'), ('GND', 'GND')]),
                module(centers[3], my, 200, 210, 'BACK button', '12 mm panel, N.O.', [('leg', 'BTN'), ('leg', 'GND')])]
        notes = ['Pin order differs between CC1101\nboards: follow the names.\nVCC is 3.3 V only.', 'Some OLEDs swap VCC\nand GND: check the\nmodule\'s own labels.',
                 'Knob turns the wrong way?\nSettings → Knob reverse.', 'Either leg to\neither wire.']
        maps = [[(p, p) for p in heads[0][1]], [(p, p) for p in heads[1][1]], [(p, p) for p in heads[2][1]], [('BTN', 'BTN'), ('GND', 'GND')]]
        table = [('GD0 → GPIO14 (TX data)', 'SCL → GPIO9,  SDA → GPIO8'), ('CSN → GPIO10, SCK → GPIO12', 'CLK → GPIO15, DT → GPIO16'),
                 ('SI → GPIO11, SO → GPIO13', 'SW → GPIO7,  BTN → GPIO6'), ('GD2 → GPIO5 (RX data)', 'VCC / + = 3.3 V')]
    else:
        mods = [module(centers[0], my, 250, 210, 'OLED 1.3"', 'SH1106 I2C', [('GND', 'GND'), ('VCC', 'VCC'), ('SCL', 'SCL'), ('SDA', 'SDA')]),
                module(centers[1], my, 300, 210, 'EC11 encoder', 'panel mount, nut on top', [('A', 'A'), ('B', 'B'), ('SW1', 'SW'), ('C', 'GND'), ('SW2', 'GND2')]),
                module(centers[2], my, 200, 210, 'BACK', '12 mm panel', [('leg', 'BTN'), ('leg', 'GND')]),
                module(centers[3], my, 280, 210, '3 LEDs, 5 mm', 'panel holders', [('all +', '+5V'), ('PWR −', 'PWR'), ('RUN −', 'RUN'), ('FLT −', 'FLT')])]
        notes = ['Check the module\'s\nown labels. Fit it\npins toward the bottom.',
                 'Link SW2 to C on the\nencoder. "+" is spare\n(for a KY-040 module).', 'Either leg to\neither wire.',
                 'Join the three long legs\n(anodes) to the +5V wire.\nEach short leg gets its\nown wire. Resistors are\non the board.']
        maps = [[(p, p) for p in heads[0][1]], [('A', 'A'), ('B', 'B'), ('SW', 'SW'), ('GND', 'GND')],
                [('BTN', 'BTN'), ('GND', 'GND')], [(p, p) for p in heads[3][1]]]
        table = [('SCL → GPIO6,  SDA → GPIO5', 'RUN → GPIO38 (through Q2)'), ('A → GPIO42, B → GPIO41', 'FAULT → GPIO2 (through Q3)'),
                 ('SW → GPIO40', 'PWR lights whenever 5 V is present'), ('BTN → GPIO39', 'LEDs run from 5 V, about 3 mA each')]
        e = mods[1]; ax.plot([e['GND2'][0], e['GND2'][0], e['GND'][0], e['GND'][0]], [e['GND2'][1] + 12, e['GND2'][1] + 36, e['GND'][1] + 36, e['GND'][1] + 12],
                             color=BLK, lw=2, ls=':', zorder=4)
    for (cx, n) in zip(centers, notes):
        pass
    for k, (mp, nt) in enumerate(zip(mods, notes)):
        xs = [p[0] for p in mp.values()]
        ax.text(min(xs) - 14, my + 100, nt, fontsize=9.8, color=INK, va='top', linespacing=1.3)
    for k, ((hname, pins), mp, sm) in enumerate(zip(heads, mods, maps)):
        for i, (hs, ms) in enumerate(sm):
            a = hp[(hname, hs)]; b = mp[ms]
            ymid = 330 + (len(sm) - 1 - i) * 13 + (k % 2) * 6
            col = SIG.get(hs, GRY)
            xs, ys = [a[0], a[0], b[0], b[0]], [a[1], ymid, ymid, b[1]]
            ax.plot(xs, ys, color=INK, lw=4.6, solid_capstyle='round', zorder=3)
            ax.plot(xs, ys, color=col, lw=2.8, solid_capstyle='round', zorder=3.1)
    if ver == 2:
        ax.add_patch(FancyBboxPatch((40, 815), 760, 120, boxstyle='round,pad=0,rounding_size=8', fc='#f4f6f8', ec=MUTED, lw=1.2))
        ax.text(56, 842, 'Radio and antenna', fontsize=12, fontweight='bold', color=INK)
        ax.text(56, 868, 'The CC1101 radio module (U7) is soldered on the board: no lead to the lid.', fontsize=10.5, color=INK)
        ax.text(56, 890, 'Press the small IPEX plug of the pigtail onto the module\'s antenna socket until it clicks,', fontsize=10.5, color=INK)
        ax.text(56, 912, 'then fit the SMA end in the gland plate hole and screw the antenna on outside.', fontsize=10.5, color=INK)
    rf = mods[0]
    sx = max(p[0] for p in rf.values()) + 10
    if ver == 1: ax.add_patch(Rectangle((sx - 14, my + 180), 34, 20, fc='#c9a227', ec=INK)); ax.text(sx - 20, my + 190, 'SMA' if ver == 1 else '', ha='right', va='center', fontsize=10)
    if ver == 1: ax.plot([sx + 20, sx + 40, sx + 40, 120], [my + 190, my + 190, 830, 830], color='#555', lw=3)
    if ver == 1: ax.add_patch(Circle((120, 830), 9, fc='#c9a227', ec=INK))
    if ver == 1: ax.text(110, 860, '15 cm SMA pigtail → bulkhead on the gland plate → antenna', fontsize=10.5, color=INK)
    tx, ty = 900 if ver == 2 else 980, 815
    ax.text(tx, ty, 'Signal → ESP32-S3', fontsize=12, fontweight='bold', color=INK)
    for i, (a, b) in enumerate(table):
        ax.text(tx, ty + 28 + i * 22, a, fontsize=10.2, color=INK); ax.text(tx + 260, ty + 28 + i * 22, b, fontsize=10.2, color=INK)
    f.savefig(out, dpi=100, facecolor=PAPER)
    plt.close(f)


if __name__ == '__main__':
    import sys
    harness(int(sys.argv[1]), sys.argv[2])
