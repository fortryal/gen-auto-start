import sys, os, random
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'firmware'))
import rf_proto as P

FAILED = False
def check(c, m):
    global FAILED
    print(('PASS ' if c else 'FAIL ') + m)
    FAILED |= not c

rng = random.Random(7)

def ev1527(bits, te=330, jitter=40, frames=6, noise=True):
    """Synthesize a captured OOK signal: random noise, then frames: bits + trailer + 31TE gap."""
    p = []
    if noise:
        for _ in range(30):
            p.append((1, rng.randint(50, 600))); p.append((0, rng.randint(50, 900)))
        p.append((1, 200))
    p.append((0, 31 * te))
    for _ in range(frames):
        for c in bits:
            h, l = (3 * te, te) if c == '1' else (te, 3 * te)
            p.append((1, h + rng.randint(-jitter, jitter))); p.append((0, l + rng.randint(-jitter, jitter)))
        p.append((1, te + rng.randint(-jitter, jitter))); p.append((0, 31 * te + rng.randint(-200, 200)))
    if noise:
        for _ in range(20):
            p.append((1, rng.randint(50, 600))); p.append((0, rng.randint(50, 900)))
    return p

ID = '10110010011101001101'
START = ID + '0001'
STOP = ID + '0010'
a = P.analyze(ev1527(START)); b = P.analyze(ev1527(START)); s = P.analyze(ev1527(STOP))
check(a and a['bits'] == START and a['repeats'] >= 5, f'decode EV1527 START {a and a["bits"]}')
check(abs(a['short'] - 330) < 40 and abs(a['long'] - 990) < 60, f'timing estimate {a["short"]}/{a["long"]}')
check(P.classify_presses(a, b) == 'fixed', 'same button twice -> fixed code')

# rolling code: 66-bit frames, first 32 bits change each press
def hcs(serial_btn):
    return ''.join(rng.choice('01') for _ in range(32)) + serial_btn
sb = ''.join(rng.choice('01') for _ in range(34))
r1 = P.analyze(ev1527(hcs(sb), te=400)); r2 = P.analyze(ev1527(hcs(sb), te=400))
check(r1 and r1['nbits'] == 66 and P.classify_presses(r1, r2) == 'rolling', 'rolling code detected')

# new identity keeps button bits, changes ID bits, same for both buttons
ns, nt = P.new_identity(a, s, lambda n: rng.getrandbits(n))
diff_old = [i for i in range(24) if START[i] != STOP[i]]
diff_new = [i for i in range(24) if ns['bits'][i] != nt['bits'][i]]
check(diff_old == diff_new and ns['bits'][:20] == nt['bits'][:20] and ns['bits'] != START, 'new ID: same button bits, new shared ID')

# synthesize -> re-analyze round trip
durs = P.build_pulses(ns, frames=5)
rt = P.analyze([(0, 12000)] + P.to_pulses(durs))
check(rt and rt['bits'] == ns['bits'] and rt['repeats'] >= 4, 'build_pulses round-trips through the decoder')
check(all(0 < d <= 30000 for d in durs) and len(durs) % 2 == 0, 'RMT-safe durations, alternating')

# pure noise -> None
noise = [(i % 2 ^ 1, rng.randint(40, 2500)) for i in range(400)]
check(P.analyze(noise) is None or P.analyze(noise)['repeats'] < 2, 'random noise does not produce a code')
print('\nALL PASS' if not FAILED else '\nSOME FAILED')
