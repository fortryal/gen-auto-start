# gas_web.py - tiny non-blocking web interface (status, commands, settings) for the Gen Auto-Start controller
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


RADIO_CMDS = ("learn_start", "learn_stop", "use_clone", "use_new", "pair", "send_start", "send_stop", "make")


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


CSS = ("body{font-family:sans-serif;margin:12px;max-width:640px}td{padding:3px 8px}"
       ".b{display:inline-block;padding:10px 14px;margin:4px;background:#1f6feb;color:#fff;border-radius:6px;text-decoration:none}"
       ".r{background:#c0392b}.g{background:#2e7d32}input,select{padding:4px}h2{margin:6px 0}"
       ".w{background:#fff3cd;border:1px solid #d39e00;padding:8px;border-radius:6px}"
       ".pf{border:1px solid #ccc;border-radius:8px;padding:8px 10px;margin:8px 0}"
       ".fr{display:flex;align-items:center;gap:6px;margin-top:6px}.fr .b{margin:0}")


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
        try:
            c, addr = self.sock.accept()
        except OSError:
            return
        try:
            c.settimeout(2.0)
            req = c.recv(1536)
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
    # changed from the factory default. On a home network, log in once with web_pin; the browser keeps a cookie that
    # stays valid until you log out or change web_pin / ap_pass.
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
        return c["web_pin"] != G.DEFAULT_PIN and cookie == self.token()

    def login_box(self):
        if self.app.cfg["web_pin"] == G.DEFAULT_PIN:
            return ("<p class=w>Buttons are locked until you set your own web_pin (or, on the controller's own Wi-Fi, "
                    "your own ap_pass). <a href='/settings'>Settings</a> - current PIN %s.</p>" % G.DEFAULT_PIN)
        return ("<form action='/login'><p>Log in once on this phone: PIN <input name=pin size=6 type=password> "
                "<button class=b>Log in</button></p></form>")

    # ---------------------------------------------------------------- pages
    def status(self, now):
        a = self.app
        c = a.ctl
        return {
            "profile": a.prof.cur()["name"], "mode": a.cfg["mode"], "state": G.STATE_NAMES[c.state], "running": c.running(), "request": c.request(),
            "alarm": c.alarm, "message": c.fault_msg if c.state == G.FAULT else c.msg,
            "run_s": int(c.run_time(now)), "exercise_in_s": c.exercise_left(now),
            "ac_hz": round(a.inp.ac_hz, 1), "vbat_board": round(a.vbat, 2),
            "attempt": c.attempts, "start_tries": a.cfg["start_tries"], "stats": a.stats, "radio": a.radio.info(), "oled": ("ok, %d kHz" % (a.disp.freq // 1000)) if a.disp.ok else "not answering", "uptime_s": int(now), "ram_free": getattr(a, "ram_free", None), "ram_min": getattr(a, "ram_min", None),
        }

    def route(self, path, q, now, cookie="", client=""):
        a = self.app
        self.hdr = b""
        auth = self.authorized(cookie, client)
        self.auth = auth
        pin_ok = q.get("pin", "") == a.cfg["web_pin"]
        allowed = auth or (pin_ok and a.cfg["web_pin"] != G.DEFAULT_PIN)
        if path == "/login":
            if a.cfg["web_pin"] == G.DEFAULT_PIN:
                return "text/html", self.page(self.login_box() + "<p><a class=b href='/'>Back</a></p>")
            if not pin_ok:
                return "text/html", self.page("<p>Wrong PIN.</p><p><a class=b href='/'>Back</a></p>")
            self.hdr = b"Set-Cookie: gas=" + self.token().encode() + b"; Max-Age=31536000; Path=/; HttpOnly\r\n"
            a.log("Web: logged in")
            return "text/html", self.page("<meta http-equiv=refresh content='1;url=/'><p>Logged in on this phone.</p>")
        if path == "/logout":
            self.hdr = b"Set-Cookie: gas=; Max-Age=0; Path=/\r\n"
            return "text/html", self.page("<meta http-equiv=refresh content='1;url=/'><p>Logged out.</p>")
        if path == "/api":
            return "application/json", json.dumps(self.status(now)).encode()
        if path == "/cmd":
            cmd = q.get("c", "")
            if not allowed and a.cfg["web_pin"] == G.DEFAULT_PIN:
                msg = "Locked: the web PIN is still the factory default. Open Settings and set your own web_pin first."
            elif allowed and cmd in ("start", "stop", "exercise", "clear", "ack"):
                a.ctl.cmd(cmd)
                a.log("Web: " + cmd)
                msg = "OK: " + cmd
            elif allowed and cmd in RADIO_CMDS:
                return "text/html", self.page(self.radio_cmd(cmd, now, q))
            else:
                msg = "Not logged in - log in on the status page" if not allowed else "Unknown command"
            return "text/html", self.page("<p>%s</p><p><a class=b href='/'>Back</a></p>" % esc(msg))
        if path == "/factory":
            if not allowed:
                return "text/html", self.page("<p>Not logged in - log in on the status page.</p><a class=b href='/settings'>Back</a>")
            every = q.get("what", "") == "all"
            word = "ERASE" if every else "RESET"
            if q.get("confirm", "").strip() != word:
                return "text/html", self.page("<p>To confirm, type %s (capital letters) in the box next to the button. "
                                              "Nothing was reset.</p><a class=b href='/settings'>Back</a>" % word)
            err = a.factory_reset(every)
            if err:
                return "text/html", self.page("<p>%s - nothing was reset.</p><a class=b href='/settings'>Back</a>" % esc(err))
            what = ("Everything erased: settings, generator profiles and codes, stats and log." if every else
                    "Settings are back to factory values; generator profiles and codes are kept.")
            return "text/html", self.page("<p>%s The controller restarts now.</p><p>Wi-Fi is back to network "
                                          "<b>GenAutoStart</b>, password <b>generator</b>, web PIN 1234: join it and open "
                                          "http://192.168.4.1</p>" % what)
        if path == "/profile":
            if not allowed:
                return "text/html", self.page("<p>Not logged in - log in on the status page.</p><a class=b href='/radio'>Back</a>")
            return "text/html", self.page(self.profile_cmd(q))
        if path == "/save":
            if not (auth or pin_ok):
                return "text/html", self.page("<p>Wrong PIN - nothing saved.</p><a class=b href='/settings'>Back</a>")
            changed = 0
            for k, v in q.items():
                if k in G.SPEC_BY_KEY:
                    spec = G.SPEC_BY_KEY[k]
                    if spec[2] is None:
                        if v in spec[5]:
                            a.cfg[k] = v; changed += 1
                    else:
                        try:
                            a.cfg[k] = int(v); changed += 1
                        except ValueError:
                            pass
                elif k in G.TEXT_SETTINGS and k != "pin":
                    if k in ("wifi_pass", "ap_pass", "web_pin") and v == "":
                        continue                      # blank secret field = keep the current value
                    a.cfg[k] = v[:64]; changed += 1
            a.cfg.update(G.sanitize_config(a.cfg))
            a.save_config()
            return "text/html", self.page("<p>Saved %d values. Wi-Fi changes apply after a restart.</p><a class=b href='/'>Status</a>" % changed)
        if path == "/radio":
            return "text/html", self.page(self.radio_page())
        if path == "/settings":
            return "text/html", self.page(self.settings_form())
        if path in ("/backup", "/logfile", "/restore") and not allowed:
            return "text/html", self.page("<p>Not logged in - log in on the status page.</p><a class=b href='/settings'>Back</a>")
        if path == "/backup":
            name = (a.cfg["name"] or "GenAutoStart").replace(" ", "_")
            return ("application/json\r\nContent-Disposition: attachment; filename=%s_backup.json" % name,
                    json.dumps(a.backup()).encode())
        if path == "/logfile":
            try:
                with open("log.txt", "rb") as f:
                    data = f.read()
            except OSError:
                data = b""
            data += ("--- recent events (seconds ago) ---\n" + "".join(
                "%ds ago  %s\n" % (int(now - t), m) for t, m in a.events[::-1])).encode()
            return "text/plain\r\nContent-Disposition: attachment; filename=GenAutoStart_log.txt", data
        if path == "/restore":
            if q.get("confirm", "") != "RESTORE":
                return "text/plain", b"Not restored: type RESTORE (capital letters) in the box."
            try:
                data = json.loads(self.body)
            except Exception:
                return "text/plain", b"Not restored: that file isn't a backup (not readable)."
            err = a.restore(data)
            return "text/plain", (("Not restored: " + err) if err else
                                  "Restored. The controller restarts in a few seconds; reload this page after that.").encode()
        if path == "/log":
            lines = "".join("<tr><td>%ds ago</td><td>%s</td></tr>" % (int(now - t), esc(m)) for t, m in a.events[::-1])
            return "text/html", self.page("<h2>Event log</h2><table>%s</table>" % lines)
        return "text/html", self.page(self.home(now))

    def home(self, now):
        s = self.status(now)
        def row(k, v):
            return "<tr><td>%s</td><td><b>%s</b></td></tr>" % (k, esc(v))
        ex = s["exercise_in_s"]
        rows = "".join([
            row("State", "%s (%s)" % (s["state"], s["mode"])),
            row("Generator profile", s["profile"]),
            row("Generator", "RUNNING" if s["running"] else "off"),
            row("Start request", "YES" if s["request"] else "no"),
            row("Message", s["message"]),
            row("Run time", "%d min" % (s["run_s"] // 60)),
            row("Next exercise", "%d min" % (ex // 60) if ex is not None else "off"),
            row("AC sense", "%.1f Hz" % s["ac_hz"]),
            row("Battery", "%s V" % s["vbat_board"]),
            row("Start attempt", "%d of %d" % (s["attempt"], s["start_tries"])),
            row("Radio", s["radio"]),
            row("Display", s["oled"]),
        ])
        btn = ("<form action='/cmd'>"
               "<button class=b name=c value=start>Start</button><button class='b r' name=c value=stop>Stop</button>"
               "<button class=b name=c value=exercise>Exercise</button><button class='b g' name=c value=clear>Clear fault</button></form>")
        warn = ""
        if not self.auth:
            if self.app.cfg["web_pin"] == G.DEFAULT_PIN:
                warn += ("<p class=w>The web PIN is still the factory default, so the buttons are locked. "
                         "<a href='/settings'>Set your own PIN</a> (current PIN: %s).</p>" % G.DEFAULT_PIN)
            else:
                warn += self.login_box()
            btn = ""
        if self.app.cfg["ap_pass"] == G.DEFAULT_AP_PASS and self.mode == "AP":
            warn += ("<p class=w>The Wi-Fi password is still the factory default. Change ap_pass in Settings: once it is "
                     "changed, anyone on this Wi-Fi can use the buttons without a PIN.</p>")
        return ("<meta http-equiv=refresh content=10><h2>%s</h2>%s<table>%s</table>%s"
                "<p><a href='/settings'>Settings</a> | <a href='/radio'>Radio / learn fob</a> | <a href='/log'>Log</a> | <a href='/api'>JSON</a>%s</p>"
                % (esc(self.app.cfg["name"]), warn, rows, btn, " | <a href='/logout'>Log out</a>" if self.auth else ""))

    def radio_cmd(self, cmd, now, q=None):
        a = self.app
        if cmd in ("learn_start", "learn_stop"):
            nm = "START" if cmd == "learn_start" else "STOP"
            a.pending = ("learn", nm)
            a.learn_msg = "%s: listening..." % nm
            a.log("Web: learn " + nm)
            msg = "Listening for the fob's %s button now." % nm
            return ("<meta http-equiv=refresh content='4;url=/radio'><p>%s</p><p>Keep holding the button. "
                    "The result shows on the Radio page in a few seconds.</p>" % esc(msg))
        if cmd == "use_clone":
            msg = a.radio.use_clone()
        elif cmd == "use_new":
            msg = a.radio.use_new_id()
        elif cmd == "make":
            if a.profile_busy():
                msg = "only when IDLE"
            elif a.radio.ready() and (q or {}).get("confirm", "").strip() != "REPLACE":
                msg = "Not changed: this profile already has codes. Type REPLACE to replace them"
            else:
                msg = a.radio.make_no_fob() + " (Pair to generator next)"
        elif cmd == "pair":
            msg = a.pair_send()
        else:
            nm = "START" if cmd == "send_start" else "STOP"
            msg = ("Sent " + nm) if a.radio.press(nm, a.cfg["press_ms"]) else "No radio code yet"
        a.log("Web radio: " + msg)
        return "<p>%s</p><p><a class=b href='/radio'>Back to Radio</a></p>" % esc(msg)

    def profile_cmd(self, q):
        a = self.app
        act = q.get("a", "")
        try:
            n = int(q.get("n", "-1"))
        except ValueError:
            n = -1
        if act == "use":
            err = a.select_profile(n)
            msg = err or "Now using " + a.prof.cur()["name"]
        elif act == "add":
            try:
                t = int(q.get("t", "0"))
            except ValueError:
                t = 0
            err = a.add_profile(q.get("name", "") or "Generator %d" % (a.prof.count() + 1), t)
            msg = err or "Added and switched to %s. Now learn its remote below." % a.prof.cur()["name"]
        elif act == "rename":
            err = a.rename_profile(n, q.get("name", ""))
            msg = err or "Renamed"
        elif act == "copy":
            try:
                src = int(q.get("src", "-1"))
            except ValueError:
                src = -1
            if a.radio.db.get("active") and q.get("confirm", "").strip() != "REPLACE":
                err = "Not copied: this profile already has codes. Type REPLACE to overwrite them"
            else:
                err = a.copy_codes(src)
            msg = err or "Codes copied into %s" % a.prof.cur()["name"]
        elif act == "delete":
            if q.get("confirm", "").strip() != "DELETE":
                err = "Not deleted: type DELETE in the box next to the Delete button"
            else:
                err = a.delete_profile(n)
            msg = err or "Deleted"
        else:
            msg = "Unknown action"
        a.log("Web profile: " + msg)
        return "<meta http-equiv=refresh content='2;url=/radio'><p>%s</p><p><a class=b href='/radio'>Back</a></p>" % esc(msg)

    def profile_box(self):
        a = self.app
        rows = []
        for i, nm in enumerate(a.prof.names()):
            cur = i == a.prof.index()
            p = a.prof.d["list"][i]
            rf = p["rf"]
            codes = {"CLONE": "clone", "NEWID": "own ID"}.get(rf.get("mode"), "no codes") if rf.get("active") else "no codes"
            acts = ""
            if self.auth:
                acts = ("<form action='/profile'><input type=hidden name=n value=%d>"
                        "%s<div class=fr><input name=name size=12 placeholder='new name'>"
                        "<button class=b name=a value=rename>Rename</button></div>%s%s</form>" % (
                            i, "" if cur else "<div class=fr><button class='b g' name=a value=use>Use this profile</button></div>",
                            self.copy_row(rf) if cur else "",
                            "" if cur else ("<div class=fr><input name=confirm size=12 placeholder='type DELETE' autocomplete=off>"
                                            "<button class='b r' name=a value=delete>Delete</button></div>")))
            rows.append("<div class=pf>%s<b>%s</b>%s<br><small>%s, start %d / stop %d presses</small>%s</div>" % (
                "&#9654; " if cur else "", esc(nm), " (in use)" if cur else "", codes,
                p["cfg"].get("start_press", 0), p["cfg"].get("stop_press", 0), acts))
        add = ""
        if self.auth and a.prof.count() < G.MAX_PROFILES:
            opts = "".join("<option value=%d>%s</option>" % (i, esc(t[0])) for i, t in enumerate(G.TEMPLATES))
            add = ("<form action='/profile' class=pf><b>Add a profile</b>"
                   "<div class=fr>Name <input name=name size=12 placeholder='name'></div>"
                   "<div class=fr>Generator make <select name=t>%s</select></div>"
                   "<div class=fr><button class=b name=a value=add>Add</button></div>"
                   "<p><small>Make sets the starting settings: Predator = 2 start presses, pair with START; WEN = 1 start "
                   "press, pair with ON+OFF, 120 s to start; Copy current = same settings as the profile in use. "
                   "Remote codes always start empty.</small></p></form>" % opts)
        busy = "<p class=w>Profiles can only be switched while the controller is IDLE.</p>" if a.profile_busy() else ""
        return ("<h3>Generator profile (%d of %d)</h3><p>Each profile keeps its own remote codes and generator settings "
                "(presses, timings, exercise). Learning below saves into the profile marked &#9654;.</p>%s%s%s"
                % (a.prof.count(), G.MAX_PROFILES, busy, "".join(rows), add))

    def copy_row(self, rf):
        a = self.app
        srcs = [(j, p["name"]) for j, p in enumerate(a.prof.d["list"]) if j != a.prof.index() and p["rf"].get("active")]
        if not srcs:
            return ""
        opts = "".join("<option value=%d>%s</option>" % (j, esc(n)) for j, n in srcs)
        rep = ("<input name=confirm size=9 placeholder='type REPLACE' autocomplete=off>" if rf.get("active") else "")
        return ("<div class=fr>Copy codes from <select name=src>%s</select></div><div class=fr>%s"
                "<button class=b name=a value=copy>Copy codes</button></div>" % (opts, rep))

    def pair_steps(self):
        if self.app.cfg.get("pair_sig") == "ON+OFF":
            return ("<p>This profile pairs the WEN way (Pair signal = ON+OFF): 1. Tap Use: new remote ID. 2. Battery switch ON. "
                    "3. Press the generator's remote pairing button once; the start/stop button flashes red. 4. Within 5 s tap "
                    "<b>Pair</b> (sends ON and OFF together). The start/stop button flashes red 4 times when it worked.</p>")
        return ("<p>This profile pairs the Predator way (Pair signal = START): 1. Tap Use: new remote ID. 2. Switch the generator's "
                "Engine/Battery to ON. 3. Hold its Engine Start/Stop switch for 10 s until its light flashes green. "
                "4. Tap <b>Pair</b> (sends START for 2.5 s).</p>")

    def radio_page(self):
        a = self.app
        L = a.radio.db.get("learned", {})
        def st(nm):
            n = len(L.get(nm, []))
            return "not learned yet" if n == 0 else ("1 press - learn it once more" if n < 2 else a.radio.verdict(nm))
        mode = a.radio.db.get("mode") if a.radio.ready() else None
        sends = {"CLONE": "your remote's own codes (clone)", "NEWID": "its own new remote ID (must be paired once)"}.get(
            mode, "nothing yet - finish steps 1 and 2")
        rows = "".join("<tr><td>%s</td><td>%s</td></tr>" % (esc(k), esc(v)) for k, v in (
            ("Radio module", a.radio.info()), ("ON / START button", st("START")), ("OFF / STOP button", st("STOP")),
            ("Last result", a.learn_msg or "-"), ("Controller sends", sends)))
        if not self.auth:
            return ("<h2>Radio / learn fob</h2>%s<table>%s</table>%s<p><a href='/'>Status</a></p>"
                    % (self.profile_box(), rows, self.login_box()))
        b = lambda c, t, cls="b": "<button class='%s' name=c value=%s>%s</button>" % (cls, c, t)
        return ("<h2>Radio / learn fob</h2>%s<h3>Remote for %s</h3><table>%s</table>"
                "<h3>1. Learn from your remote</h3>"
                "<p>Use the handheld remote that already starts this generator (the Predator remote, or a 1527 fob such as the "
                "DieseRC that you have paired to it). The controller listens to the remote; the generator is not involved in this step.</p>"
                "<p>Hold the remote about 30 cm from the antenna. <b>Press and hold</b> its ON button, tap <b>Learn START</b> while "
                "still holding it, and keep holding for 2 s. Do it a second time so the controller can check the code repeats. "
                "Then do the same with the OFF button and <b>Learn STOP</b>, twice.</p>"
                "<p><b>fixed</b> = the code repeats and can be copied (what you want). <b>rolling</b> = it changes every press "
                "and cannot be copied: use a 1527 fob instead. <b>no code heard</b> = hold it closer and try again.</p>"
                "<form action='/cmd'>%s%s</form>"
                "<h3>2. Use your remote's codes</h3>"
                "<p>Learning only records the codes; nothing is sent until you choose this. <b>Use: clone remote</b> makes the "
                "controller send exactly your remote's codes, so the generator treats it as that same remote. "
                "It works straight away, with no pairing. This is the normal choice.</p>"
                "<form action='/cmd'>%s</form>"
                "<h3>3. Test it</h3>"
                "<p>These send one button press, as the controller does in AUTO. <b>Send START really starts the generator</b>; "
                "Send STOP stops it. Have the generator's Engine/Battery switch ON.</p>"
                "<form action='/cmd'>%s%s</form>"
                "<details><summary><b>Advanced: a separate remote ID (most people skip this)</b></summary>"
                "<p><b>Use: new remote ID</b> keeps your remote's button codes but makes up a new remote identity, so the "
                "controller becomes its own remote: losing or re-pairing your handheld remote then won't affect it, and it can "
                "control a generator your remote isn't paired to. The generator doesn't know the new ID, so pair it once:</p>"
                "%s<p>Pair is only needed after choosing a new remote ID, never after Clone. To go back, tap Use: clone remote.</p>"
                "<form action='/cmd'>%s%s</form></details>"
                "<details><summary><b>No fob to learn from?</b></summary>"
                "<p><b>Make codes without a fob</b> creates a new remote ID with the button values and timing the Predator "
                "5000 accepts (taken from a 1527 fob that works with it). Then pair it once, as above. Not known for other "
                "generators: for a WEN, learn its fob.</p><form action='/cmd'>%s%s</form></details>"
                "<p><a href='/'>Status</a> | <a href='/log'>Log</a></p>"
                % (self.profile_box(), esc(a.prof.cur()["name"]), rows, b("learn_start", "Learn START"), b("learn_stop", "Learn STOP"),
                   b("use_clone", "Use: clone remote", "b g"),
                   b("send_start", "Send START"), b("send_stop", "Send STOP", "b r"),
                   self.pair_steps(), b("use_new", "Use: new remote ID"), b("pair", "Pair"),
                   "<div class=fr><input name=confirm size=9 placeholder='type REPLACE' autocomplete=off></div>"
                   if a.radio.ready() else "", b("make", "Make codes without a fob")))

    def settings_form(self):
        cfg = self.app.cfg
        rows = []
        for k, d, lo, hi, step, unit, label in G.SPEC:
            if lo is None:
                opts = "".join("<option%s>%s</option>" % (" selected" if o == cfg[k] else "", o) for o in unit)
                inp = "<select name=%s>%s</select>" % (k, opts)
            else:
                inp = "<input name=%s value='%d' size=6> %s (%d-%d)" % (k, cfg[k], "" if unit in ("bool",) else esc(unit), lo, hi)
            rows.append("<tr><td>%s%s</td><td>%s</td></tr>" % (esc(label), " *" if k in G.PROFILE_KEYS else "", inp))
        for k in ("name", "wifi_ssid", "wifi_pass", "ap_pass", "web_pin"):
            t = "password" if "pass" in k else "text"
            secret = k in ("wifi_pass", "ap_pass", "web_pin")
            val = "" if secret and not self.auth else cfg[k]      # never show secrets to a visitor who isn't logged in
            hint = " (leave blank to keep)" if secret and not self.auth else ""
            rows.append("<tr><td>%s</td><td><input name=%s type=%s value='%s'>%s</td></tr>" % (k, k, t, esc(val), hint))
        return ("<h2>Settings</h2><form action='/save'><table>%s</table>"
                "<p>%s<button class=b>Save</button></p></form>"
                "<p>* = belongs to the generator profile in use (%s); the others are shared by all profiles.</p>"
                "<p>Booleans: 1 = on, 0 = off. ap_pass is the password of the controller's own Wi-Fi: once changed from the "
                "default, anyone on that Wi-Fi can use the buttons without a PIN. web_pin is the login PIN on your home Wi-Fi; "
                "changing it (or ap_pass) logs every phone out.</p>"
                "<h3>Backup</h3><p>Save everything to your phone: settings (including Wi-Fi passwords and PIN), every "
                "generator profile with its remote codes, and the stats. Keep the file private.</p>"
                "<p><a class=b href='/backup'>Download backup</a> <a class=b href='/logfile'>Download log</a></p>"
                "<p><b>Restore a backup</b> (replaces all settings, profiles and codes; only while IDLE; restarts):</p>"
                "<div class=fr><input type=file id=bf accept='.json,application/json'></div>"
                "<div class=fr><input id=bc size=9 placeholder='type RESTORE' autocomplete=off>"
                "<button class='b r' onclick='rs()'>Restore</button></div><p id=bm></p>"
                "<script>function rs(){var f=document.getElementById('bf').files[0],m=document.getElementById('bm');"
                "if(!f){m.textContent='Choose the backup file first.';return}var r=new FileReader();"
                "r.onload=function(){m.textContent='Sending...';fetch('/restore?confirm='+encodeURIComponent("
                "document.getElementById('bc').value),{method:'POST',body:r.result}).then(function(x){return x.text()})"
                ".then(function(t){m.textContent=t}).catch(function(){m.textContent='No answer - check the Wi-Fi'})};"
                "r.readAsText(f)}</script>"
                "<h3>Reset</h3><p>Both resets set Wi-Fi, passwords and the web PIN back to the factory values "
                "(network GenAutoStart, password generator, PIN 1234) and restart the controller. Only while IDLE.</p>"
                "<form action='/factory'><input type=hidden name=what value=settings><p><b>Reset settings</b>, keep the "
                "generator profiles and codes. Type RESET: <input name=confirm size=7 autocomplete=off> "
                "<button class=b>Reset settings</button></p></form>"
                "<form action='/factory'><input type=hidden name=what value=all><p><b>Factory reset</b>, erase everything "
                "(settings, all profiles and codes, stats, log). Type ERASE: <input name=confirm size=7 autocomplete=off> "
                "<button class='b r'>Erase everything</button></p></form>"
                % ("".join(rows), "" if self.auth else "Current PIN <input name=pin type=password size=6> ",
                   esc(self.app.prof.cur()["name"])))

    def page(self, inner):
        return ("<!DOCTYPE html><html><head><meta name=viewport content='width=device-width,initial-scale=1'>"
                "<title>Gen Auto-Start</title><style>%s</style></head><body>%s</body></html>" % (CSS, inner)).encode()
