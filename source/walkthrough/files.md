## Files the controller keeps

The controller keeps its own files on the ESP32's flash. It creates them itself the first time it needs them, so never copy the copies on your PC onto the board. All are written by `main.py`, through the safe `save_json` (write `.tmp`, then rename), so a power cut can't leave half a file.

| File | What it holds | Read | Written |
| --- | --- | --- | --- |
| `config.json` | Live settings: every setting in the settings table, plus the Wi-Fi names and passwords, the web PIN and the controller's name | At boot; cleaned by `sanitize_config` | Saving settings (OLED or web), switching or adding a profile, Reset settings, Restore |
| `profiles.json` | Up to 4 generator profiles, each with its name, its remote codes and its generator settings, plus which one is in use | At boot | At every boot, saving settings, any profile change, clone, new ID, codes without a fob, erase, copy codes, Restore |
| `stats.json` | The counters on the STATS page | At boot | Reaching IDLE, RUNNING or FAULT; every 10 min; Reset stats; Restore |
| `log.txt` | The event log, one line per event: seconds since that boot, then the message | Download log (web) | Every log message; cut to the last 80 lines past 16 KB |

Factory reset deletes all four; Reset settings rewrites only `config.json`. **Download backup** puts `config.json`, `profiles.json` and `stats.json` together in one file on your phone; **Restore** writes them back and restarts.

**`config.json`** (shortened; the values shown are the defaults)

```json
{"mode": "AUTO", "dry_active": "CLOSED", "req_on_s": 30, "req_off_s": 60, "min_run_m": 30,
 "ex_en": 1, "ex_int_m": 600, "ex_run_m": 5, "start_press": 2, "press_ms": 500, "...": "...",
 "wifi_ssid": "", "wifi_pass": "", "ap_pass": "generator", "web_pin": "1234", "name": "GenAutoStart"}
```

It holds your Wi-Fi password and PIN, so treat it (and a backup file) as private.

**`profiles.json`** (one profile shown; the bits are made-up examples)

```json
{"active": 0,
 "list": [
  {"name": "Pred 5000 CR",
   "rf": {"mode": "CLONE",
          "active":  {"START": {"bits": "011010011100101001010100", "nbits": 24, "short": 343, "long": 1065,
                                "trailer": 343, "gap": 10633, "repeats": 5, "variants": 1},
                      "STOP":  {"bits": "011010011100101001011000", "...": "..."}},
          "learned": {"START": [{"...": "press 1"}, {"...": "press 2"}],
                      "STOP":  [{"...": "press 1"}, {"...": "press 2"}]}},
   "cfg": {"start_press": 2, "stop_press": 1, "pair_sig": "START", "press_ms": 500, "gap_ms": 1500,
           "start_wait_s": 45, "stop_wait_s": 45, "run_conf_s": 5, "start_tries": 3, "retry_wait_s": 60,
           "detect": "AC", "ex_en": 1, "ex_int_m": 600, "ex_run_m": 5}}
 ]}
```

- `active` (top level): which profile is in use, counting from 0.
- `rf.mode`: CLONE (sends your fob's codes) or NEWID (its own remote ID, paired once). `rf.active` is what is actually sent; `rf.learned` keeps the last 2 captures of each button, used to check the code is fixed.
- Each code: `bits` = the 24-bit code (20-bit remote ID + 4 button bits), `short`/`long` = pulse lengths in µs, `trailer` = the closing pulse, `gap` = the pause between copies, `repeats` = how many copies were heard, `variants` = how many different codes were heard in that capture.
- `cfg`: the generator settings that belong to this profile (`PROFILE_KEYS` in `gas_core.py`).

**`stats.json`**

```json
{"starts_ok": 41, "starts_fail": 2, "run_s": 178200, "exercises": 30, "unexpected": 1, "faults": 0, "last_run_s": 2520}
```

Good starts, failed starts, total run time in seconds, exercise runs, times the generator stopped by itself, faults, and the last run's length in seconds. (Example numbers.)

**`log.txt`**

```
12 Boot v1.0.0 (power on), profile Pred 5000 CR, RF CLONE 24b te343/1065 gap10ms
12 Exercise timer after power-up: next in 10 min
612 Start try 1/3 (exercise)
631 Running (exercise)
```

The number is seconds since that boot, so it starts again after every restart; the boot line marks each restart.
