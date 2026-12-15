# gas_web.py - non-blocking web server for the Gen Auto-Start controller: serves the page (www.gz) and a small JSON API
import socket
import json
import hashlib
import binascii
import gas_core as G


def unquote(s):
    s = s.replace("+", " ")
    out = bytearray()
    i = 0
    b = s.encode()
    while i < len(b):
        c = b[i]
        if c == 37 and i + 2 < len(b):      # '%'
            try:
                out.append(int(b[i + 1:i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        out.append(c)
        i += 1
    return out.decode()


def parse_query(q):
    d = {}
    for part in q.split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
            d[unquote(k)] = unquote(v)
    return d


PAGE_FILE = "www.gz"           # the web page: one gzipped HTML file (fonts and icons inside), built from source/web


class Web:
    def __init__(self, app):
        self.app = app
        self.sock = None
        self.sta = None
        self.ap = None
        self.ip = ""
        self.mode = "off"
        self.t_start = 0
        self.hdr = b""
        self.auth = False
        self.t_err = 0
        self.tries = 0
        self.body = b""
        self.pend = []               # connections accepted but whose request hasn't arrived yet: (socket, address, time)

    def start(self, now):
        cfg = self.app.cfg
        if not cfg["web_en"]:
            return
        self.tries += 1
        try:
            import gc
            gc.collect()
            import network
            if self.sock:
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
            for pc in self.pend:
                pc[0].close()
            self.pend = []
            if cfg["wifi_ssid"] and self.tries <= 3:
                self.sta = network.WLAN(network.STA_IF)
                self.sta.active(True)
                self.sta.connect(cfg["wifi_ssid"], cfg["wifi_pass"])
                self.mode = "STA..."
            else:
                self.start_ap()
                try:                     # own network only: home Wi-Fi radio not needed
                    network.WLAN(network.STA_IF).active(False)
                except Exception:
                    pass
            self.t_start = now
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", 80))
            s.listen(2)
            s.setblocking(False)
            self.sock = s
        except Exception as e:
            print("web start", e)
            self.mode = "error"
            self.t_err = now
            self.sock = None

    def start_ap(self):
        import network
        self.ap = network.WLAN(network.AP_IF)
        self.ap.active(True)
        name = self.app.cfg["name"] or "GenAutoStart"
        pw = self.app.cfg["ap_pass"]
        if len(pw) < 8:                  # WPA2 needs 8+ characters; the ESP32 refuses shorter ones
            pw = G.DEFAULT_AP_PASS
        try:
            self.ap.config(ssid=name, password=pw, authmode=3)
        except Exception:
            self.ap.config(essid=name, password=pw, authmode=3)
        self.mode = "AP"
        self.ip = self.ap.ifconfig()[0]

    def poll(self, now):
        if not self.sock:
            if self.mode == "error" and now - self.t_err >= 20:
                self.start(now)          # retry; after 3 failed tries it uses its own network
            return
        if self.sta and self.mode == "STA...":
            if self.sta.isconnected():
                self.mode = "STA"
                self.ip = self.sta.ifconfig()[0]
            elif now - self.t_start > 30 and not self.ap:
                self.start_ap()          # fall back so the box is always reachable
        # Browsers often open spare connections in advance and send nothing on them. Waiting for those froze the
        # whole box (knob, screen) for up to 2 s, so new connections wait here, unblocked, until their request
        # arrives; one that sends nothing for 5 s is closed. At most one request is handled per loop pass.
        try:
            c, addr = self.sock.accept()
            c.setblocking(False)
            self.pend.append((c, addr, now))
            if len(self.pend) > 4:
                self.pend.pop(0)[0].close()
        except OSError:
            pass
        req = None
        for i, (c, addr, t) in enumerate(self.pend):
            try:
                req = c.recv(1536)
            except OSError:              # nothing yet (EAGAIN)
                if now - t > 5:
                    self.pend.pop(i)
                    c.close()
                    return
                continue
            self.pend.pop(i)
            break
        if req is None:
            return
        if not req:                      # the browser closed it without asking anything
            c.close()
            return
        try:
            c.setblocking(True)
            c.settimeout(2.0)
            self.body = b""
            if req[:5] == b"POST ":        # restore upload: read the body (Content-Length bytes, at most 32 KB)
                head, _, body = req.partition(b"\r\n\r\n")
                n = 0
                for h in head.split(b"\r\n"):
                    if h[:15].lower() == b"content-length:":
                        n = int(h[15:].strip())
                n = min(n, 32768)
                while len(body) < n:
                    more = c.recv(min(1024, n - len(body)))
                    if not more:
                        break
                    body += more
                self.body = body
            line = req.split(b"\r\n", 1)[0].decode()
            parts = line.split(" ")
            path = parts[1] if len(parts) > 1 else "/"
            q = {}
            if "?" in path:
                path, qs = path.split("?", 1)
                q = parse_query(qs)
            cookie = ""
            for h in req.split(b"\r\n")[1:]:
                if h[:7].lower() == b"cookie:":
                    for kv in h[7:].decode().split(";"):
                        kv = kv.strip()
                        if kv.startswith("gas="):
                            cookie = kv[4:]
            inm = ""
            for h in req.split(b"\r\n")[1:]:
                if h[:14].lower() == b"if-none-match:":
                    inm = h[14:].decode().strip()
            if path == "/" or path == "/index.html":
                self.send_page(c, inm)
                return
            ctype, body = self.route(path, q, now, cookie, addr[0] if addr else "")
            c.send(b"HTTP/1.0 200 OK\r\nContent-Type: " + ctype.encode() + b"\r\nCache-Control: no-store\r\n"
                   + self.hdr + b"\r\n")
            for i in range(0, len(body), 1024):
                c.send(body[i:i + 1024])
        except Exception as e:
            print("web req", e)
        finally:
            c.close()

    # ---------------------------------------------------------------- access
    # On the controller's own Wi-Fi (192.168.4.x) the Wi-Fi password is the protection: no PIN once ap_pass has been
    # changed from the factory default. Otherwise the page asks for the PIN once; the browser keeps a cookie that stays
    # valid until you log out or change web_pin / ap_pass. While either is still the factory default the page shows a
    # warning on Home.
    def token(self):
        c = self.app.cfg
        h = hashlib.sha256(("gas|%s|%s" % (c["web_pin"], c["ap_pass"])).encode())
        return binascii.hexlify(h.digest()).decode()[:24]

    def on_own_wifi(self, client):
        return client.startswith("192.168.4.")

    def authorized(self, cookie, client):
        c = self.app.cfg
        if self.on_own_wifi(client) and c["ap_pass"] != G.DEFAULT_AP_PASS:
            return True
        return cookie == self.token()

    def send_page(self, c, inm):
        """Stream the gzipped page from flash in 1 kB pieces (never held in RAM whole). The browser keeps a copy and
        asks again with If-None-Match; an unchanged page is answered with 304 and nothing else."""
        import os
        try:
            size = os.stat(PAGE_FILE)[6]
        except OSError:
            c.send(b"HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\n\r\nThe web page file www.gz is missing: copy it to the board.")
            return
        etag = '"%s-%d"' % (G.VERSION, size)
        if inm == etag:
            c.send(b"HTTP/1.0 304 Not Modified\r\nETag: " + etag.encode() + b"\r\n\r\n")
            return
        c.send(b"HTTP/1.0 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Encoding: gzip\r\n"
               b"Cache-Control: no-cache\r\nETag: " + etag.encode() + b"\r\nContent-Length: " + str(size).encode() + b"\r\n\r\n")
        with open(PAGE_FILE, "rb") as f:
            while True:
                b = f.read(1024)
                if not b:
                    break
                c.send(b)

    # ---------------------------------------------------------------- JSON API
    # GET  /api/status            everything the page shows, once a second
    # GET  /api/hist?r=h|d         hour or day chart points [lowest, average, highest]
    # POST /api/login {pin}       sets the login cookie;  /api/logout clears it
    # POST /api/cmd {c}           start, stop, exercise, clear, ack
    # POST /api/set {key: value}  settings (numbers, choices and the text settings)
    # POST /api/gen {a, i, ...}   use, rename, delete, send, timing
    # POST /api/setup {a, ...}    guided add / teach / connect steps
    # POST /api/reset {what}      hist, set or all
    # GET  /api/backup  /api/log  files;   POST /api/restore (backup file as the body)
    STATES = {G.IDLE: "IDLE", G.START_PRESS: "STARTING", G.START_WAIT: "STARTING", G.RETRY_WAIT: "RETRY",
              G.RUNNING: "RUNNING", G.EXT_RUN: "RUNNING", G.STOP_PRESS: "STOPPING", G.STOP_WAIT: "STOPPING",
              G.FAULT: "FAULT"}
    WHY = {"DEMAND": "inv", "EXERCISE": "test", "MANUAL": "you"}
    SECRET = ("wifi_pass", "ap_pass", "web_pin")

    def gens(self):
        out = []
        for p in self.app.prof.d["list"]:
            act = p["rf"].get("active", {})
            st = act.get("START", {}).get("bits", "")
            mode = p["rf"].get("mode", "")
            out.append({"name": p["name"], "make": p["make"], "cfg": p["cfg"], "ready": bool(act.get("START") and act.get("STOP")),
                        "src": "own" if mode == "NEWID" else ("learned" if p["make"] == "custom" else "clone"),
                        "bits": [act.get(k, {}).get("bits", "") for k in ("START", "STOP")],
                        "te": [act.get("START", {}).get("short", 0), act.get("START", {}).get("long", 0)],
                        "hex": ("%05X" % int(st[:20], 2)) if len(st) >= 20 else ""})
        return out

    def status(self, now):
        a = self.app
        c = a.ctl
        cfg = a.cfg
        st = self.STATES.get(c.state, "IDLE")
        rf, qf = c.run_f, c.req_f
        return {
            "v": G.VERSION, "st": st, "ext": c.state == G.EXT_RUN, "fault": c.fault_msg if c.state == G.FAULT else "",
            "fk": c.fault_kind, "alarm": c.alarm, "msg": c.msg, "mode": cfg["mode"].lower(),
            "why": "ext" if c.state == G.EXT_RUN else self.WHY.get(c.reason, "you"),
            "tr": c.attempts, "str": c.stop_attempts, "st_s": int(now - c.t_state), "run_s": int(c.run_time(now)),
            "req": c.request_raw, "reqd": c.request(),
            "req_s": int(now - qf.since) if (qf.cand and not qf.out and qf.since is not None) else 0,
            "on_s": int(now - rf.since) if (rf.cand and not rf.out and rf.since is not None) else 0,
            "reqoff_s": int(now - qf.since) if (not qf.cand and qf.out and qf.since is not None) else 0,
            "off_s": int(now - rf.since) if (not rf.cand and rf.out and rf.since is not None) else 0,
            "hz": round(a.inp.ac_hz, 1), "vbat": round(a.vbat, 2), "hzH": a.hist["hz"].m, "vbH": a.hist["vb"].m, "rqH": a.hist["rq"].m,
            "ex_left": c.exercise_left(now), "radio": a.radio.ok(),
            "gens": self.gens(), "active": a.prof.index(),
            "cfg": {k: v for k, v in cfg.items() if k not in self.SECRET},
            "ap_default": cfg["ap_pass"] == G.DEFAULT_AP_PASS, "pin_default": cfg["web_pin"] == G.DEFAULT_PIN,
            "auth": self.auth, "stats": a.stats, "setup": a.setup_state(),
            "log": [[int(now - t), m] for t, m in a.events[::-1]],
            "ip": self.ip, "net": self.mode, "up": int(now),
        }

    def ok(self, msg="", **kw):
        d = {"ok": True, "msg": msg}
        d.update(kw)
        return "application/json", json.dumps(d).encode()

    def err(self, msg):
        return "application/json", json.dumps({"ok": False, "msg": msg}).encode()

    def route(self, path, q, now, cookie="", client=""):
        a = self.app
        self.hdr = b""
        self.auth = self.authorized(cookie, client)
        try:
            body = json.loads(self.body) if self.body and path != "/api/restore" else {}
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        if path == "/api/status":
            return "application/json", json.dumps(self.status(now)).encode()
        if path == "/api/hist":                   # hour or day charts: asked for when the view changes, then each minute
            r = q.get("r", "h")
            return "application/json", json.dumps({k: h.get(r) for k, h in a.hist.items()}).encode()
        if path == "/api/login":
            if str(body.get("pin", "")) != a.cfg["web_pin"]:
                return self.err("That PIN is wrong. Try again.")
            self.hdr = b"Set-Cookie: gas=" + self.token().encode() + b"; Max-Age=31536000; Path=/; HttpOnly\r\n"
            a.log("Web page: logged in")
            return self.ok()
        if path == "/api/logout":
            self.hdr = b"Set-Cookie: gas=; Max-Age=0; Path=/\r\n"
            return self.ok()
        if path.startswith("/api/") and not self.auth:
            return self.err("locked")
        if path == "/api/cmd":
            cmd = body.get("c", "")
            if cmd not in ("start", "stop", "exercise", "clear", "ack"):
                return self.err("unknown command")
            a.ctl.cmd(cmd)
            if cmd != "clear":                  # the controller itself logs "Alarm cleared"
                a.log("Web page: " + {"start": "Start pressed", "stop": "Stop pressed", "exercise": "Run now pressed",
                                      "ack": "alarm silenced"}[cmd])
            return self.ok()
        if path == "/api/set":
            return self.set_cfg(body)
        if path == "/api/gen":
            return self.gen_cmd(body)
        if path == "/api/setup":
            return self.setup_cmd(body)
        if path == "/api/reset":
            what = body.get("what", "")
            if what == "hist":
                a.reset_stats()
                del a.events[:]
                return self.ok("History cleared")
            if what in ("set", "all"):
                e = a.factory_reset(what == "all")
                return self.err(e) if e else self.ok("Restarting")
            return self.err("unknown reset")
        if path == "/api/backup":
            return ("application/json\r\nContent-Disposition: attachment; filename=GenAutoStart_backup.json",
                    json.dumps(a.backup()).encode())
        if path == "/api/log":
            try:
                with open("log.txt", "rb") as f:
                    data = f.read()
            except OSError:
                data = b""
            return "text/plain\r\nContent-Disposition: attachment; filename=GenAutoStart_log.txt", data
        if path == "/api/restore":
            try:
                data = json.loads(self.body)
            except Exception:
                return self.err("That file isn't a backup from this box.")
            e = a.restore(data)
            return self.err(e) if e else self.ok("Restored. Restarting")
        return self.err("not found")

    def set_cfg(self, body):
        """Change settings. Numbers and choices are checked against their ranges; Wi-Fi changes restart the box."""
        a = self.app
        restart = False
        for k, v in body.items():
            if k in G.SPEC_BY_KEY:
                spec = G.SPEC_BY_KEY[k]
                if spec[2] is None:
                    if v not in spec[5]:
                        return self.err("bad value for " + k)
                    a.cfg[k] = v
                else:
                    try:
                        a.cfg[k] = int(v)
                    except (TypeError, ValueError):
                        return self.err("bad value for " + k)
                if k == "web_en":
                    restart = True
            elif k in G.TEXT_SETTINGS:
                v = str(v)[:64]
                if k == "ap_pass" and (len(v) < 8 or v == G.DEFAULT_AP_PASS):
                    return self.err("Use at least 8 characters, not the default.")
                if k == "web_pin" and not (v.isdigit() and 4 <= len(v) <= 8):
                    return self.err("Use 4 to 8 digits.")
                if k == "wifi_pass" and v and len(v) < 8:
                    return self.err("Wi-Fi passwords are at least 8 characters.")
                a.cfg[k] = v
                restart = restart or k in ("wifi_ssid", "wifi_pass", "ap_pass", "name")
            else:
                return self.err("unknown setting " + k)
        a.cfg.update(G.sanitize_config(a.cfg))
        a.save_config()
        if "web_pin" in body or "ap_pass" in body:      # the login cookie depends on both: issue a new one
            self.hdr = b"Set-Cookie: gas=" + self.token().encode() + b"; Max-Age=31536000; Path=/; HttpOnly\r\n"
        if restart:
            a.reboot_at = a.clock.now() + 2
            return self.ok("Restarting to apply Wi-Fi changes")
        return self.ok("Saved")

    def gen_cmd(self, body):
        a = self.app
        act = body.get("a", "")
        try:
            i = int(body.get("i", -1))
        except (TypeError, ValueError):
            i = -1
        if not (0 <= i < a.prof.count()):
            return self.err("no such generator")
        if act == "use":
            e = a.select_profile(i)
            return self.err(e) if e else self.ok("Using " + a.gen_name())
        if act == "rename":
            e = a.rename_profile(i, body.get("name", ""))
            return self.err(e) if e else self.ok("Renamed")
        if act == "delete":
            e = a.delete_profile(i)
            return self.err(e) if e else self.ok("Deleted")
        if act == "send":
            if i != a.prof.index():
                return self.err("Use this generator first")
            nm = "STOP" if body.get("b") == "STOP" else "START"
            a.ctl.cmd("test_" + nm.lower())
            return self.ok(G.cap(nm) + " sent")
        if act == "timing":
            p = a.prof.d["list"][i]
            if i == a.prof.index() and a.profile_busy():
                return self.err("Stop the generator to change its timing.")
            cfg = dict(a.cfg)
            cfg.update(p["cfg"])
            for k, v in body.get("cfg", {}).items():
                if k in G.PROFILE_KEYS:
                    try:
                        cfg[k] = int(v)
                    except (TypeError, ValueError):
                        return self.err("bad value for " + k)
            clean = G.sanitize_config(cfg)
            p["cfg"] = {k: clean[k] for k in G.PROFILE_KEYS}
            if i == a.prof.index():
                a.prof.apply(a.cfg)
            a.save_config()
            return self.ok("Saved")
        return self.err("unknown")

    def setup_cmd(self, body):
        a = self.app
        act = body.get("a", "")
        if act == "begin":
            gi = body.get("gi")
            gi = int(gi) if isinstance(gi, int) or (isinstance(gi, str) and gi.isdigit()) else None
            mk = a.prof.d["list"][gi]["make"] if gi is not None and 0 <= gi < a.prof.count() else body.get("make", "pred")
            e = a.setup_begin(mk, gi)
            return self.err(e) if e else self.ok()
        if not a.setup:
            return self.err("No setup running. Start again.")
        if act == "learn":
            e = a.setup_learn(body.get("b", "START"))
        elif act == "clone":
            m = a.setup_use_codes()
            return self.ok(m) if m.startswith("cloned") else self.err(m)
        elif act == "newid":
            m = a.setup_new_id()
            return self.ok(m) if m.startswith("codes") else self.err(m)
        elif act == "pair":
            m = a.pair_send()
            return self.ok(m) if m.startswith("Sent") else self.err(m)
        elif act == "presses":
            e = a.setup_presses(body.get("start", "one"), body.get("stop", "one"))
        elif act == "test":
            e = a.setup_test(body.get("b", "START"))
        elif act == "finish":
            e = a.setup_finish(body.get("name", ""), bool(body.get("use", True)))
        elif act == "cancel":
            a.setup_cancel()
            e = None
        else:
            e = "unknown"
        return self.err(e) if e else self.ok()
