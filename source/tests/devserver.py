"""Desktop test bench: runs the real firmware (main.py, gas_core, gas_web, gas_ui) on mocked hardware, serves the
real web page and API on http://localhost:8800, and simulates a Predator 5000, its fob, the inverter's dry contact
and the AC sense. Used by test_page.py; also handy to try the page by hand.

  python3 devserver.py            (then open http://localhost:8800)

Test hooks (GET):  /dev/req?on=1   inverter asks for power      /dev/fail?on=1  generator refuses to start
                   /dev/nostop?on=1 generator ignores Stop       /dev/stall      engine stops by itself
                   /dev/fob?id=B49B3&make=pred   the fob the box hears when it listens
                   /dev/state      JSON with the simulated generator's state
"""
import sys, os, json, threading, time as _rt, importlib.util
_REAL_TIME = _rt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, '..', '..')
sys.path.insert(0, os.path.join(root, 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
mt = importlib.util.module_from_spec(spec); spec.loader.exec_module(mt); sys.modules['time'] = mt
work = os.environ.get('GAS_DIR', '/tmp/gas_dev'); os.makedirs(work, exist_ok=True); os.chdir(work)
if os.environ.get('GAS_FRESH', '1') == '1':
    for f in os.listdir('.'):
        os.remove(f)
import sim_env as E
import rf_proto as P
import gas_core as G
import main as M

PAGE = os.environ.get('GAS_PAGE', os.path.join(root, 'source', 'web', 'page.html'))
lock = threading.Lock()
T0 = _rt.time()
E.t_ms[0] = 0
app = M.App()
sys.modules['time'] = _REAL_TIME          # the firmware keeps the mock; the web server needs the real one
app.inp.poll_ac = lambda: app.inp.ac_hz          # the bench sets ac_hz itself


class Gen:
    """A Predator-like generator: Start pressed start_press times within 4 s cranks it, power after 3 s; Stop -> off
    after 2 s. Listens for the active START/STOP codes of whatever the box sends."""
    def __init__(self):
        self.on = False; self.at_on = None; self.at_off = None; self.starts = []
        self.fail = False; self.nostop = False; self.seen = 0; self.need = 2
        self.req = False

    def tick(self, now):
        db = app.radio.db
        act = db.get('active', {})
        sb, tb = act.get('START', {}).get('bits'), act.get('STOP', {}).get('bits')
        for t, bits in E.rf_frames[self.seen:]:
            if bits and bits == sb:
                self.starts = [x for x in self.starts if now - x < 6] + [now]
                cfg = app.setup['cfg'] if app.setup else app.cfg
                if len(self.starts) >= cfg.get('start_press', 1) and not self.on and self.at_on is None and not self.fail:
                    self.at_on = now + 3; self.starts = []
            elif bits and bits == tb and self.on and not self.nostop:
                self.at_off = now + 2
        self.seen = len(E.rf_frames)
        if self.at_on is not None and now >= self.at_on:
            self.on = True; self.at_on = None
        if self.at_off is not None and now >= self.at_off:
            self.on = False; self.at_off = None
        app.inp.ac_hz = (59.8 + (now * 7 % 1) * 0.4) if self.on else 0.0
        E.dry_closed[0] = self.req if app.cfg['dry_active'] == 'CLOSED' else not self.req


GEN = Gen()
FOB = {'id': 'B49B3', 'make': 'pred'}


def fob_capture(ms=1500, max_edges=3000, feed=None):
    """What the box hears while learning: the fob's code for the button it is listening for."""
    nm = FOB.get('btn', 'START')
    rid = bin(int(FOB['id'], 16))[2:].zfill(20)
    btn = P.NOFOB.get(FOB['make'], P.PREDATOR_NOFOB)
    bits = rid + (btn['start'] if nm == 'START' else btn['stop'])
    c = dict(bits=bits, nbits=24, repeats=5, short=btn['short'], long=btn['long'], trailer=btn['short'], gap=btn['short'] * 31, variants=1)
    return [(0, 12000)] + P.to_pulses(P.build_pulses(c, 5))


app.radio.capture = fob_capture
_do_pending = app.do_pending


def do_pending(now, feed):
    if app.pending:
        FOB['btn'] = app.pending[1]                    # which button the box is listening for
    _do_pending(now, feed)


app.do_pending = do_pending


def loop():
    while True:
        with lock:
            E.t_ms[0] = int((_rt.time() - T0) * 1000 * SPEED[0])
            now = app.clock.now()
            GEN.tick(now)
            try:
                app.step(None)
            except Exception as e:                       # keep the bench alive; show the error
                print('step error:', repr(e))
        _rt.sleep(0.02)


SPEED = [float(os.environ.get('GAS_SPEED', '1'))]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, ctype, body, extra=b''):
        self.send_response(code)
        self.send_header('Content-Type', ctype.split('\r\n')[0])
        for ln in ctype.split('\r\n')[1:]:
            k, v = ln.split(': ', 1); self.send_header(k, v)
        for ln in extra.decode().split('\r\n'):
            if ln:
                k, v = ln.split(': ', 1); self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def handle_any(self, body=b''):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ('/', '/index.html'):
            return self._send(200, 'text/html; charset=utf-8', open(PAGE, 'rb').read())
        if u.path.startswith('/dev/'):
            k = u.path[5:]
            with lock:
                if k == 'req': GEN.req = q.get('on') == '1'
                elif k == 'fail': GEN.fail = q.get('on') == '1'
                elif k == 'nostop': GEN.nostop = q.get('on') == '1'
                elif k == 'stall': GEN.on = False
                elif k == 'fob': FOB.update({x: q[x] for x in ('id', 'make') if x in q})
                elif k == 'speed': SPEED[0] = float(q.get('x', 1))
                st = {'on': GEN.on, 'req': GEN.req, 'frames': len(E.rf_frames), 'state': G.STATE_NAMES[app.ctl.state],
                      'gens': app.prof.names(), 'active': app.prof.index(), 'setup': bool(app.setup)}
            return self._send(200, 'application/json', json.dumps(st).encode())
        cookie = ''
        for kv in (self.headers.get('Cookie') or '').split(';'):
            kv = kv.strip()
            if kv.startswith('gas='):
                cookie = kv[4:]
        client = os.environ.get('GAS_CLIENT', '192.168.1.50')     # home Wi-Fi: the PIN is needed
        with lock:
            app.web.body = body
            ctype, out = app.web.route(u.path, q, app.clock.now(), cookie, client)
            hdr = app.web.hdr
            if app.pending:                                    # learning blocks the real loop for 1.5 s; do it now
                app.do_pending(app.clock.now(), None)
        self._send(200, ctype, out, hdr)

    def do_GET(self):
        self.handle_any()

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        self.handle_any(self.rfile.read(n) if n else b'')


if __name__ == '__main__':
    threading.Thread(target=loop, daemon=True).start()
    port = int(os.environ.get('GAS_PORT', '8800'))
    print('GenAutoStart bench on http://localhost:%d' % port)
    ThreadingHTTPServer(('127.0.0.1', port), H).serve_forever()
