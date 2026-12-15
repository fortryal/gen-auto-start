# rf_proto.py - 433 MHz OOK remote analysis / synthesis (pure Python; runs on MicroPython and CPython)
# Works with fixed-code PWM remotes (EV1527 / PT2262 style): each bit = one high + one low pulse,
# short-high/long-low = 0, long-high/short-low = 1, frames separated by a long low "sync gap".
# Rolling-code remotes (KeeLoq/HCS301) are detected (frames change on every press) and reported.

GAP_MIN_US = 4000        # a low longer than this separates frames
MIN_BITS = 12


def _median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return 0
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) // 2


def split_frames(pulses):
    """pulses: list of (level, dur_us). Returns (frames, gaps); each frame = list of durations starting HIGH,
    ending HIGH (odd length)."""
    frames, gaps = [], []
    cur = []
    for level, d in pulses:
        if level == 0 and d >= GAP_MIN_US:
            if cur and cur[0][0] == 1 and len(cur) % 2 == 1:
                frames.append([x[1] for x in cur])
                gaps.append(d)
            cur = []
            continue
        if not cur and level == 0:
            continue                      # frames must start with a high
        cur.append((level, d))
    return frames, gaps


def decode_frame(durs):
    """durs: odd-length list hi,lo,hi,lo,...,hi(trailer). Returns (bits, shape) or (None, None)."""
    n = (len(durs) - 1) // 2
    if n < MIN_BITS:
        return None, None
    bits = []
    his, los = [], []
    for k in range(n):
        h, l = durs[2 * k], durs[2 * k + 1]
        if h <= 0 or l <= 0:
            return None, None
        r = h / l
        if 0.55 < r < 1.8:                # ambiguous: not PWM
            return None, None
        bits.append('1' if h > l else '0')
        his.append(h); los.append(l)
    short = [min(his[k], los[k]) for k in range(n)]
    long_ = [max(his[k], los[k]) for k in range(n)]
    shape = dict(short=_median(short), long=_median(long_), trailer=durs[-1])
    return ''.join(bits), shape


def analyze(pulses):
    """Return dict describing the strongest repeated code in a capture, or None."""
    frames, gaps = split_frames(pulses)
    counts = {}
    shapes = {}
    for f in frames:
        bits, shape = decode_frame(f)
        if bits is None:
            continue
        counts[bits] = counts.get(bits, 0) + 1
        shapes.setdefault(bits, []).append(shape)
    if not counts:
        return None
    best = max(counts, key=lambda b: counts[b])
    sh = shapes[best]
    return dict(bits=best, nbits=len(best), repeats=counts[best],
                short=_median([s['short'] for s in sh]), long=_median([s['long'] for s in sh]),
                trailer=_median([s['trailer'] for s in sh]), gap=_median(gaps) if gaps else 10000,
                variants=len(counts))


def classify_presses(a, b):
    """a, b: analyze() results of two separate presses of the SAME button."""
    if not a or not b:
        return 'none'
    if a['bits'] == b['bits']:
        return 'fixed'
    if a['nbits'] == b['nbits'] and a['nbits'] >= 60:
        return 'rolling'
    diff = sum(1 for x, y in zip(a['bits'], b['bits']) if x != y)
    return 'rolling' if diff > 4 else 'noisy'


def new_identity(start, stop, rand_bits):
    """Make a new remote: keep the bits that differ between START and STOP (button bits), replace the
    bits they share (the remote's ID) with random ones. rand_bits: callable(n) -> int."""
    a, b = start['bits'], stop['bits']
    if len(a) != len(b):
        raise ValueError('START and STOP codes differ in length')
    # EV1527 (24 bits) = 20-bit ID + 4 button bits: only the ID part may change, or the generator's receiver could
    # read the buttons as different keys. Other lengths: every bit the two codes share counts as ID.
    id_len = 20 if len(a) == 24 else len(a)
    same = [i for i in range(id_len) if a[i] == b[i]]
    r = rand_bits(len(same))
    na, nb = list(a), list(b)
    for k, i in enumerate(same):
        bit = '1' if (r >> k) & 1 else '0'
        na[i] = bit
        nb[i] = bit
    s2, t2 = dict(start), dict(stop)
    s2['bits'] = ''.join(na)
    t2['bits'] = ''.join(nb)
    return s2, t2


def combine(start, stop):
    """Both buttons held together (e.g. the WEN pairing step "press ON and OFF simultaneously").
    On EV1527-type fixed-code remotes the ID bits stay the same and the button bits of the two buttons
    are OR-ed, so: keep the shared bits, set each differing bit that is 1 in either code."""
    a, b = start['bits'], stop['bits']
    if len(a) != len(b):
        raise ValueError('START and STOP codes differ in length')
    c = dict(start)
    c['bits'] = ''.join('1' if (x == '1' or y == '1') else '0' for x, y in zip(a, b))
    return c


def build_pulses(code, frames=8):
    """Durations (us) alternating HIGH/LOW starting HIGH, for RMT write_pulses(data=1)."""
    out = []
    sh, lo = int(code['short']), int(code['long'])
    for _ in range(frames):
        for c in code['bits']:
            if c == '1':
                out += [lo, sh]
            else:
                out += [sh, lo]
        out += [int(code['trailer']), int(min(code['gap'], 30000))]
    return out


def to_pulses(durs, start_level=1):
    lv = start_level
    out = []
    for d in durs:
        out.append((lv, d))
        lv ^= 1
    return out


def describe(code):
    if not code:
        return 'none'
    return '%db te%d/%d gap%dms' % (code['nbits'], code['short'], code['long'], code['gap'] // 1000)


# Button values and timing of the 1527 fob (DieseRC) that the Predator 5000 accepts, read from a learned fob on
# 2026-12-06: 24-bit EV1527, ON = 0100, OFF = 1000, short 343 us, long 1065 us.
PREDATOR_NOFOB = {"start": "0100", "stop": "1000", "short": 343, "long": 1065}
# The WEN DF452iX fob, read from the user's learned WEN fob on 2026-12-14: 24-bit EV1527, ON = 0001, OFF = 0010,
# short about 335 us, long about 950 us. Not yet tried as a new remote ID on a real WEN.
WEN_NOFOB = {"start": "0001", "stop": "0010", "short": 335, "long": 950}
NOFOB = {"pred": PREDATOR_NOFOB, "wen": WEN_NOFOB}


def make_codes(rnd, spec=PREDATOR_NOFOB):
    """START and STOP codes with a random 20-bit remote ID, for a profile with no fob to learn from."""
    while True:
        n = rnd(20)
        if 0 < n < (1 << 20) - 1:        # avoid all-0 / all-1 IDs
            break
    rid = "".join("1" if n & (1 << (19 - i)) else "0" for i in range(20))
    mk = lambda btn: dict(bits=rid + btn, nbits=24, repeats=5, short=spec["short"], long=spec["long"],
                          trailer=spec["short"], gap=spec["short"] * 31, variants=1)
    return mk(spec["start"]), mk(spec["stop"])
