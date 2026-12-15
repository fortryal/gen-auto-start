import sys, os, importlib.util
from PIL import Image, ImageDraw, ImageFont
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
T = importlib.util.module_from_spec(spec); sys.modules['time'] = T; spec.loader.exec_module(T)
import sim_env as E
import gas_hw as H
P = H.PIN_ENC_SW
E.pins[P] = 1; E.t_ms[0] = 1000
b = H.Button(P)
def edge(v, dt):
    E.t_ms[0] += dt; E.pins[P] = v; E.irqs[P](None)
# quick 60 ms press with bounce, all between two polls (main loop busy)
edge(0, 5); edge(1, 2); edge(0, 2); E.t_ms[0] += 60; edge(1, 0); edge(0, 3); edge(1, 2)
E.t_ms[0] += 200
assert b.poll() == "click"; assert b.poll() is None
# two quick presses between polls -> two clicks
for _ in range(2):
    edge(0, 50); edge(1, 80)
E.t_ms[0] += 100
assert b.poll() == "click" and b.poll() == "click" and b.poll() is None
# a firm 0.9 s press is still a click (back needs a full 1 s hold)
edge(0, 50); E.t_ms[0] += 900
assert b.poll() is None; edge(1, 10); E.t_ms[0] += 100
assert b.poll() == "click"
# long hold (1.1 s) -> long, no click
edge(0, 50); E.t_ms[0] += 1100
assert b.poll() == "long"; edge(1, 10); E.t_ms[0] += 100
assert b.poll() is None
# (the panel menus, including Start needing Yes, are tested in test_panel.py)
print("ALL PASS")
