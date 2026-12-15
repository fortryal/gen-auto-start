## Files the controller keeps

The controller keeps its own files on the ESP32's flash. It creates them itself the first time it needs them, so never copy the copies on your PC onto the board. All are written by `main.py`, through the safe `save_json` (write `.tmp`, then rename), so a power cut can't leave half a file. The web page `www.gz` is the one file you copy on yourself; the board only reads it.

| File | What it holds | Read | Written |
| --- | --- | --- | --- |
| `config.json` | Live settings: every setting in the settings table, plus the Wi-Fi names and passwords, the web PIN and the box's name | At boot; converted and cleaned by `sanitize_config` | Saving settings (panel or web), switching or adding a generator, Reset settings, Restore; once after an upgrade from 1.0.0 |
| `profiles.json` | Up to 4 generators, each with its name, make, remote codes and own timing, plus which one is in use | At boot | At every boot, saving settings, any generator change, finishing a setup, Restore |
| `stats.json` | The counters on the History pages | At boot | Reaching IDLE, RUNNING or FAULT; every 10 min; Clear history; Restore |
| `history.json` | The Day charts: 96 fifteen-minute points each for AC Hz, battery volts and the inverter's request | At boot | Every 15 minutes |
| `log.txt` | The event log, one line per event: seconds since that boot, then the message | Download log (web) | Every log message; cut to the last 80 lines past 16 KB |

Factory reset deletes all five; Reset settings rewrites only `config.json`. **Backup** puts `config.json`, `profiles.json` and `stats.json` together in one file on your phone; **Restore** writes them back and restarts.

**`config.json`** (shortened; the values shown are the defaults)

```json
{"mode": "AUTO", "dry_active": "CLOSED", "req_on_s": 10, "req_off_s": 10, "min_run_m": 5, "max_run_m": 0,
 "run_conf_s": 10, "off_conf_s": 10, "tries": 3, "retry_wait_s": 20,
 "ex_en": 1, "ex_int_m": 540, "ex_run_m": 5, "ex_boot_m": 10, "detect": "AC", "beep_start": 1, "beep_alarm": 1,
 "start_press": 2, "start_ms": 500, "...": "...",
 "wifi_ssid": "", "wifi_pass": "", "ap_pass": "generator", "web_pin": "1234", "name": "GenAutoStart"}
```

It holds your Wi-Fi password and PIN, so treat it (and a backup file) as private. The page never receives `wifi_pass`, `ap_pass` or `web_pin`.

**`profiles.json`** (one generator shown; the bits are made-up examples)

```json
{"active": 0,
 "list": [
  {"name": "Shop Predator", "make": "pred",
   "rf": {"mode": "CLONE",
          "active":  {"START": {"bits": "101101001001101100110100", "nbits": 24, "short": 343, "long": 1065,
                                "trailer": 343, "gap": 10633, "repeats": 5, "variants": 1},
                      "STOP":  {"bits": "101101001001101100111000", "...": "..."}},
          "learned": {"START": [{"...": "press 1"}, {"...": "press 2"}],
                      "STOP":  [{"...": "press 1"}, {"...": "press 2"}]}},
   "cfg": {"start_press": 2, "stop_press": 1, "start_ms": 500, "stop_ms": 500, "gap_ms": 1500,
           "start_wait_s": 30, "stop_wait_s": 30}}
 ]}
```

- `active` (top level): which generator is in use, counting from 0. The list is empty on a new or factory-reset box.
- `make`: `pred`, `wen` or `custom` (other generator). It sets the starting timing and the pairing signal.
- `rf.mode`: CLONE (sends your remote's codes) or NEWID (the box's own remote ID, paired once). `rf.active` is what is actually sent; `rf.learned` keeps the last 2 captures of each button, used to check the code is fixed.
- Each code: `bits` = the 24-bit code (20-bit remote ID + 4 button bits), `short`/`long` = pulse lengths in µs, `trailer` = the closing pulse, `gap` = the pause between copies, `repeats` = how many copies were heard, `variants` = how many different codes were heard in that capture.
- `cfg`: the generator's own timing (`PROFILE_KEYS` in `gas_core.py`).

**`stats.json`**

```json
{"starts_ok": 41, "starts_fail": 2, "run_s": 178200, "exercises": 30, "unexpected": 1, "faults": 0, "last_run_s": 2520}
```

Good starts, failed starts, total run time in seconds, exercise runs, times the generator stopped by itself, faults, and the last run's length in seconds. (Example numbers.)

**`history.json`** (shortened)

```json
{"hz": {"d": [[0.0, 0.0, 0.0], [59.7, 60.0, 60.3]]}, "vb": {"d": [[51.0, 51.2, 51.4], "..."]}, "rq": {"d": [[0, 0.4, 1], "..."]}}
```

Each point is `[lowest, average, highest]` over 15 minutes. An inverter point of 0.4 means it was asking for 40 % of that time.

**`log.txt`**

```
12 Box started: firmware 1.1.0 (power on), Shop Predator
12 RF CLONE 24b te343/1065 gap10ms
12 Next exercise run in 10 min
612 Starting (exercise run)
631 Running (exercise run)
931 Stopping (exercise run done)
945 Stopped after 5 min
```

The number is seconds since that boot, so it starts again after every restart; the "Box started" line marks each restart. Technical lines (the radio code, the memory check every 10 minutes) are only in this file, not in the History on the box or the web page.
