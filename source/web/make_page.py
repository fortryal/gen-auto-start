# make_page.py - one-off: builds page.html (the controller's web page) from the approved browser prototype.
# Keeps the prototype's styles and view functions word for word and adds a data layer that talks to the box's
# JSON API instead of the prototype's simulation. After this, page.html is the file to edit.
import json, re, sys

proto = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/proto/index.html"
P = open(proto).read()
js = re.findall(r'<script>\n(\{.*?\n\})\n</script>', P, re.S)[-1]
lines = js.split('\n')
starts = [i for i, l in enumerate(lines) if re.match(r'^(function |const |let |/\*)', l)] + [len(lines) - 1]
B = {}
for a, b in zip(starts, starts[1:]):
    m = re.match(r'^(?:function |const |let )([\w$]+)', lines[a])
    name = m.group(1) if m else lines[a][:30]
    B[name] = B.get(name, '') + '\n'.join(lines[a:b]) + '\n'

styles = re.findall(r'<style>\n(.*?)\n</style>', P, re.S)
head_style = styles[0]                     # colours, base elements
dev_style = styles[2]                      # the page itself (.dev ... textarea)


def rp(t, a, b):
    assert a in t, a[:90]
    return t.replace(a, b, 1)


views = ''
for n in ['chart', 'RG', 'bchart', 'rqchart', 'spark', 'stateInfo', 'hero', 'hv', 'xcard', 'homeCards', 'updHome', 'vHome',
          'vGens', 'vGen', 'vWiz', 'vPrefs', 'vHist', 'TG', 'tim', 'boxTools', 'route', 'render', 'head']:
    views += B[n]
views = rp(views, "R.hist[R.range].hz", "R.hist.hz")
views = rp(views, "B=r==='m'?null:R.hist[r].vb", "B=r==='m'?null:R.hist.vb")
views = rp(views, "a=r==='m'?(R.rqH||[]).map(v=>v):((R.hist[r]||{}).rq||[]).map(p=>p[1])", "a=r==='m'?(R.rqH||[]):(R.hist.rq||[]).map(p=>p[1])")
views = rp(views, "${S.cfg.ap_pass==='generator'&&S.cfg.web_en?`",
           "${S.pinDef?`<div class=\"note bad\" style=\"align-items:flex-start\"><i class=\"ti ti-shield-exclamation\" aria-hidden=\"true\" style=\"margin-top:3px\"></i><span style=\"flex:1\">The PIN is still 1234. Anyone who can reach this page could change things. <a href=\"#prefs\">Change it in Settings</a>.</span></div>`:''}${S.apDef&&S.cfg.web_en?`")
views = views.replace("c.ap_pass==='generator'", "S.apDef")
views = rp(views, """<div class="mono" style="background:var(--soft);border-radius:8px;padding:10px">ID ${esc(g.hex)}<br>Start ${bits(g.hex)} ${MK[g.make].btn[0]}<br>Stop&nbsp; ${bits(g.hex)} ${MK[g.make].btn[1]}<br>${MK[g.make].short}/${MK[g.make].long} µs · 24-bit EV1527</div>""",
           """<div class="mono" style="background:var(--soft);border-radius:8px;padding:10px">${g.paired?`ID ${esc(g.hex)}<br>Start ${esc(g.bits[0])}<br>Stop&nbsp; ${esc(g.bits[1])}<br>${g.te[0]}/${g.te[1]} µs · ${g.bits[0].length}-bit`:'No codes yet. Teach its remote first.'}</div>""")
views = rp(views, """<div class="r2"><button data-a="tstart" data-i="${i}">Send Start</button><button data-a="tstop" data-i="${i}">Send Stop</button></div>
 <p class="hint">Sends one press, the same as your handheld remote.</p>""", """${act?`<div class="r2"><button data-a="tstart" data-i="${i}">Send Start</button><button data-a="tstop" data-i="${i}">Send Stop</button></div>
 <p class="hint">Sends one press, the same as your handheld remote.</p>`:'<p class="hint">Use this generator first to send it a test press.</p>'}""")
views = rp(views, "Nothing yet. Start the generator or turn on the inverter in the test controls.", "Nothing yet.")
for a, b in [("inp('req_off_s',1,600)", "inp('req_off_s',0,1800)"), ("inp('req_on_s',1,600)", "inp('req_on_s',0,600)"),
             ("inp('ex_int_h',1,720)", "inp('ex_int_h',1,11.5,0.5)"), ("inp('ex_run_m',1,60)", "inp('ex_run_m',1,30)")]:
    views = rp(views, a, b)
views = rp(views, """inp=(k,mn,mx)=>`<input type="number" inputmode="numeric" data-k="${k}" min="${mn}" max="${mx}" value="${c[k]}" ${dis} aria-label="${k}">`""",
           """inp=(k,mn,mx,st)=>`<input type="number" inputmode="decimal" data-k="${k}" min="${mn}" max="${mx}" step="${st||1}" value="${c[k]}" ${dis} aria-label="${k}">`""")
views = rp(views, "Keeps your generators and history.</div>", "Keeps your generators and history. The box restarts.</div>")
views = rp(views, "PIN 1234, history cleared.</div>", "PIN 1234, history cleared. The box restarts.</div>")
views = rp(views, """  ${w.make!=='custom'&&!w.listening&&L.s===0?""", """  ${w.bad?`<div class="note bad" style="align-items:flex-start;margin-top:10px"><i class="ti ti-alert-triangle" aria-hidden="true" style="margin-top:3px"></i><span>${w.bad}</span></div>`:''}
  ${w.make!=='custom'&&!w.listening&&(L.s===0||w.rolling)?""")

core = ''.join(B[n] for n in ['$', 'esc', 'MK', 'SRC', 'dur', 'tt', 'WHY', 'dlg', 'close', 'ask', 'blindAC', 'hzTxt'])
core = core.replace("const SRC={", "const SRC={none:'No codes yet',")

new = open(__file__.replace('make_page.py', 'page_data.js')).read()

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GenAutoStart</title>
<style>
/*@@FONTS@@*/
{head_style}
.page{{max-width:520px;margin:0 auto;padding:16px}}
@media(max-width:560px){{.page{{padding:0}}.dev{{border-radius:0;border:0}}}}
{dev_style}
#offline{{position:fixed;left:0;right:0;top:0;display:none;align-items:center;justify-content:center;gap:8px;padding:10px 14px;background:var(--bad);color:#fff;font-size:14px;z-index:12}}
</style>
</head>
<body>
<div id="offline"><span id="offmsg">Can't reach the box. Check you're on its Wi-Fi.</span></div>
<div class="page">
<section class="dev" aria-label="GenAutoStart">
<div class="bar"><b id="bname">GenAutoStart</b><span class="pill" id="pill">Off</span><button class="lock" id="lockb"></button></div>
<nav class="tabs" id="tabs"><a href="#home">Home</a><a href="#gens">Generators</a><a href="#prefs">Settings</a><a href="#history">History</a></nav>
<div id="view"></div>
</section>
</div>
<div id="dlg" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:10;align-items:center;justify-content:center;padding:16px"><div id="dbox" style="background:var(--card);border-radius:16px;padding:20px;width:100%;max-width:380px"></div></div>
<div id="toast" style="position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:var(--ink);color:var(--card);padding:10px 16px;border-radius:10px;font-size:15px;display:none;z-index:11;max-width:90vw"></div>
<script>
{{
{core}
{views}
{new}
}}
</script>
</body>
</html>
"""
out = __file__.replace('make_page.py', 'page.html')
open(out, 'w').write(page)
print(out, len(page))
