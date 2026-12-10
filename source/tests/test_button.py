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
# long hold -> long, no click
edge(0, 50); E.t_ms[0] += 900
assert b.poll() == "long"; edge(1, 10); E.t_ms[0] += 100
assert b.poll() is None
# confirm: Start needs Yes; an extra press lands on No
import gas_ui
class Ctl:
    alarm = False
    def __init__(s): s.cmds = []
    def cmd(s, c): s.cmds.append(c)
class A: pass
a = A(); a.ctl = Ctl()
u = gas_ui.UI(a)
u.event("click", 0); assert u.level == "menu" and u.sel == 0
u.event("click", 0); assert u.level == "confirm" and a.ctl.cmds == []
u.event("click", 0); assert u.level == "menu" and a.ctl.cmds == []     # No -> back to menu
u.event("click", 0); u.event("cw", 0); u.event("click", 0)
assert a.ctl.cmds == ["start"] and u.level == "home"
u.event("click", 0); u.event("cw", 0); u.event("click", 0); u.event("back", 0)
assert u.level == "home" and a.ctl.cmds == ["start"]
print("ALL PASS")
