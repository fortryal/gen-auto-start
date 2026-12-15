"""The web server's poll() with real sockets on this PC: a browser's spare connection that sends nothing must not
hold up the main loop, and a normal request must still be answered. Also checks the firmware for str methods
that MicroPython doesn't have (the board runs MicroPython; this PC runs CPython, which has them all).
  python3 test_webpoll.py"""
import os, sys, re, socket, time, threading
here = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(here, '..', '..', 'firmware')
sys.path.insert(0, os.path.join(here, 'mock'))
sys.path.insert(0, FW)
import gas_web

ok = True


def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name)
    ok &= bool(cond)


# --- 1. str methods missing from MicroPython (ESP32 build) -----------------------------------------------
BAD = r'\.(title\(\)|ljust\(|rjust\(|zfill\(|capitalize\(|swapcase\(|isalnum\(|isprintable\(|casefold\(|expandtabs\(|' \
      r'translate\(|maketrans\(|removeprefix\(|removesuffix\(|isidentifier\(|istitle\(|isnumeric\(|isdecimal\(|format_map\()'
found = []
for f in sorted(os.listdir(FW)):
    if f.endswith('.py'):
        for n, ln in enumerate(open(os.path.join(FW, f)), 1):
            if re.search(BAD, ln.split('#')[0]):
                found.append('%s:%d %s' % (f, n, ln.strip()))
check('no str methods MicroPython lacks' + ('' if not found else ': ' + '; '.join(found)), not found)


# --- 2. poll() never waits for a silent connection --------------------------------------------------------
class App:                                    # just enough of main.App for route()
    cfg = {"web_pin": "1234", "ap_pass": "generator"}

    def __init__(self):
        self.clock = type('C', (), {'now': lambda s: time.time()})()


w = gas_web.Web(App())
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('127.0.0.1', 0)); srv.listen(4); srv.setblocking(False)
port = srv.getsockname()[1]
w.sock = srv
w.route = lambda path, q, now, cookie, ip: ("application/json", b'{"ok": true}')

idle = socket.create_connection(('127.0.0.1', port))          # a spare connection: connects, sends nothing
time.sleep(0.05)
t0 = time.time()
for _ in range(20):
    w.poll(time.time())
dt = time.time() - t0
check('20 loop passes with a silent connection take under 0.2 s (took %.3f s)' % dt, dt < 0.2)

got = {}


def client():
    s = socket.create_connection(('127.0.0.1', port))
    s.sendall(b'GET /api/status HTTP/1.0\r\n\r\n')
    data = b''
    while True:
        d = s.recv(1024)
        if not d:
            break
        data += d
    got['r'] = data


th = threading.Thread(target=client); th.start()
t_end = time.time() + 2
while th.is_alive() and time.time() < t_end:
    w.poll(time.time()); time.sleep(0.005)
th.join(1)
check('a real request is still answered', got.get('r', b'').endswith(b'{"ok": true}'))
check('the silent connection is still waiting, not dropped yet', len(w.pend) == 1)
w.poll(time.time() + 6)
check('a connection silent for 5 s is closed', len(w.pend) == 0)
idle.close()

print('ALL PASS' if ok else 'SOME FAILED')
sys.exit(0 if ok else 1)
