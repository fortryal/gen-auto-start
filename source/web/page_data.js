/* ---------------- data from the box (GET /api/status once a second) ---------------- */
let S={gens:[],active:0,mode:'auto',cfg:{name:'GenAutoStart',detect:'AC',tries:3},stats:{ok:0,fail:0,run_s:0,ex:0},log:[],apDef:false,pinDef:false};
let R={st:'IDLE',range:'m',hist:{hz:[],vb:[],rq:[]},hzH:[],vbH:[],rqH:[],hz:0,vbat:0,req:false,un:false,gv:-1,wiz:null,topen:false,radioBad:false,last:null,off:false};
const gen=()=>S.gens[S.active]||null;
const tgen=()=>{if(R.tg==null||!S.gens[R.tg])R.tg=S.active;return S.gens[R.tg]||null};
const ago=s=>s<60?s+' s ago':s<7200?Math.round(s/60)+' min ago':s<172800?Math.round(s/3600)+' h ago':Math.round(s/86400)+' d ago';
const FM={start:t=>`It didn't start after ${t} tries. If you heard it running, check the AC sense leads.`,stop:t=>`It didn't stop after ${t} tries. The generator is still running.`,unexpected:()=>'It stopped by itself 3 times in an hour. Check fuel, oil and the generator.'};
async function api(path,body){
 const o=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:typeof body==='string'?body:JSON.stringify(body)};
 try{const r=await fetch(path,o);const j=await r.json();if(!j.ok&&j.msg==='locked'){R.un=false;need(()=>{})}return j}catch(e){return{ok:false,msg:"Can't reach the box. Check you're on its Wi-Fi."}}
}
const act=async(path,body,okMsg)=>{const j=await api(path,body);if(j.msg!=='locked')toast(j.ok?(okMsg||j.msg||'Done'):(j.msg||'Something went wrong'));poll();return j};
function adopt(j){
 const c=j.cfg;R.last=j;
 S.cfg={...c,max_run_h:c.max_run_m/60,ex_int_h:c.ex_int_m/60,vbat_cal:c.vbat_cal/1000};
 S.mode=j.mode;S.active=Math.max(0,j.active);S.apDef=j.ap_default;S.pinDef=j.pin_default;
 S.gens=j.gens.map(g=>({...g,paired:g.ready,t:g.cfg,src:g.ready?g.src:'none'}));
 S.stats={ok:j.stats.starts_ok||0,fail:j.stats.starts_fail||0,run_s:j.stats.run_s||0,ex:j.stats.exercises||0};
 S.log=j.log.map(([s,m])=>({t:ago(s),m}));
 Object.assign(R,{st:j.st,tr:j.tr,str:j.str,why:j.why,stT:j.st_s,runT:j.run_s,req:j.req,reqT:j.req_s,offT:j.reqoff_s,confT:j.on_s,offC:j.off_s,
  hz:j.hz,vbat:j.vbat,hzH:j.hzH,vbH:j.vbH,rqH:j.rqH,nextEx:j.ex_left||0,fmsg:j.fault?(FM[j.fk]||(()=>j.fault))(c.tries):'',mute:j.st==='FAULT'&&!j.alarm,radioBad:!j.radio,un:j.auth});
 $('#bname').textContent=c.name;document.title=c.name;
}
const sig=j=>JSON.stringify([j.st,j.active,j.mode,j.auth,j.gens,j.cfg,j.ap_default,j.pin_default,j.stats,j.log.length,j.radio,j.fault,j.alarm,j.setup&&[j.setup.start,j.setup.stop,j.setup.listening,j.setup.start_v,j.setup.stop_v,j.setup.codes,j.setup.msg]]);
let lastSig='',busy=false;
async function poll(){
 if(busy)return;busy=true;
 try{const r=await fetch('/api/status');const j=await r.json();R.off=false;$('#offline').style.display='none';
  adopt(j);syncWiz(j.setup);const s=sig(j),typing=['INPUT','SELECT','TEXTAREA'].includes((document.activeElement||{}).tagName)&&$('#view').contains(document.activeElement);
  if(s!==lastSig&&!typing&&$('#dlg').style.display!=='flex'){lastSig=s;render()}else liveUpdate()}
 catch(e){R.off=true;$('#offline').style.display='flex'}
 busy=false;
}
async function loadHist(){if(R.range==='m')return;try{const r=await fetch('/api/hist?r='+R.range);R.hist=await r.json();updHome()}catch(e){}}
function liveUpdate(){head();if(route()==='home'){const h=$('#hero');if(h)h.innerHTML=hero();updHome()}}
function need(fn){if(R.un)return fn();ask({title:'Enter your PIN',body:'Changes need the PIN.',input:'',type:'password',ph:'PIN',ok:'Unlock'},v=>{api('/api/login',{pin:v}).then(j=>{if(j.ok){R.un=true;close();poll();setTimeout(fn,0)}else{$('#dErr').textContent=j.msg}});return 'Checking...'})}

/* ---------------- setup steps (the learning itself happens on the box) ---------------- */
function syncWiz(s){
 const w=R.wiz;if(!w)return;
 if(!s){if(w.step!=='make')R.wiz=null;return}
 const fx=(n,v)=>n>=2&&v==='fixed'?2:Math.min(n,1);
 w.learn={s:fx(s.start,s.start_v),p:fx(s.stop,s.stop_v)};w.listening=s.listening;
 const roll=[s.start_v,s.stop_v].includes('rolling');
 w.rolling=roll;
 w.bad=roll?`This remote changes its code every press, so it can't be copied.${w.make!=='custom'?' Make a new remote ID instead.':''}`
  :[s.start_v,s.stop_v].includes('noisy')?'That press was unclear. Hold the remote a little closer and listen again.'
  :(s.msg&&s.msg.indexOf('no code')>=0?'Nothing heard. Hold the button down, about a foot from the box.':'');
}
function wiz(o){R.wiz={...R.wiz,...o};render()}
function later(step,ms,next){wiz({step});const w=R.wiz;setTimeout(()=>{if(R.wiz===w)wiz(typeof next==='function'?next():next)},ms)}
async function wizFinish(){
 const w=R.wiz,body={a:'finish'};
 if(w.gi==null){body.name=(($('#wName')||{}).value||'').trim();body.use=($('#wUse')||{checked:true}).checked}
 const j=await api('/api/setup',body);
 if(!j.ok){toast(j.msg);return}
 R.wiz=null;R.gv=w.gi!=null?w.gi:-1;toast(w.gi!=null?'Remote updated':'Generator added');poll();
}
const pressTime=()=>{const t=((R.last||{}).setup||{}).cfg||{start_press:1,start_ms:500,gap_ms:1500};return t.start_press*t.start_ms+(t.start_press-1)*t.gap_ms+3000};
const afterStop=()=>{if(R.wiz.gi!=null){setTimeout(wizFinish,0);return{step:'stopping'}}return{step:'name'}};

/* ---------------- actions ---------------- */
const A={
 start:()=>need(()=>act('/api/cmd',{c:'start'},'Starting')),
 stop:()=>need(()=>act('/api/cmd',{c:'stop'},'Stopping')),
 exnow:()=>need(()=>act('/api/cmd',{c:'exercise'},'Exercise run starting')),
 clear:()=>need(()=>act('/api/cmd',{c:'clear'},'Cleared')),
 mode:e=>need(async()=>{const v=e.dataset.v;if(v===S.mode)return;const j=await act('/api/set',{mode:v.toUpperCase()},v==='auto'?'Automatically':'Manually');if(j.ok&&v==='manual'&&R.st==='RUNNING')toast('It keeps running until you tap Stop')}),
 unlock:()=>need(()=>{}),
 rng:e=>{R.range=e.dataset.v;document.querySelectorAll('#rng button').forEach(b=>b.classList.toggle('on',b.dataset.v===R.range));R.hist={hz:[],vb:[],rq:[]};updHome();loadHist()},
 gopen:e=>{R.gv=+e.dataset.i;R.topen=false;render()},
 gback:()=>{R.gv=-1;render()},
 use:e=>need(()=>act('/api/gen',{a:'use',i:+e.dataset.i})),
 tstart:e=>need(()=>act('/api/gen',{a:'send',i:+e.dataset.i,b:'START'})),
 tstop:e=>need(()=>act('/api/gen',{a:'send',i:+e.dataset.i,b:'STOP'})),
 ren:e=>need(()=>{const i=+e.dataset.i;ask({title:'Rename',input:S.gens[i].name,ok:'Save'},v=>{v=(v||'').trim();if(!v)return 'Enter a name.';act('/api/gen',{a:'rename',i,name:v.slice(0,20)})})}),
 del:e=>need(()=>{const i=+e.dataset.i,g=S.gens[i];ask({title:`Delete ${g.name}?`,body:'Its remote connection is removed from this box. Your generator and handheld remote are not affected.',ok:'Delete',danger:1},()=>{R.gv=-1;act('/api/gen',{a:'delete',i})})}),
 recon:e=>need(async()=>{const i=+e.dataset.i,g=S.gens[i],j=await api('/api/setup',{a:'begin',gi:i});if(!j.ok)return toast(j.msg);R.wiz={gi:i,make:g.make,src:g.src,learn:{s:0,p:0},step:g.src==='own'?'connect':'teach'};poll();render()}),
 newidg:e=>need(async()=>{const i=+e.dataset.i,g=S.gens[i],j=await api('/api/setup',{a:'begin',gi:i});if(!j.ok)return toast(j.msg);R.wiz=g.src==='own'?{gi:i,make:g.make,src:'clone',learn:{s:0,p:0},step:'teach'}:{gi:i,make:g.make,src:g.src,learn:{s:0,p:0},step:'newid'};poll();render()}),
 addhome:()=>need(()=>{R.wiz={step:'make',learn:{s:0,p:0},use:true};location.hash='#gens';render()}),
 add:()=>need(()=>{if(!['IDLE','FAULT'].includes(R.st)){toast('Stop the generator first');return}R.wiz={step:'make',learn:{s:0,p:0},use:true};render()}),
 wcancel:()=>{const gi=R.wiz.gi;R.wiz=null;R.gv=gi!=null?gi:-1;api('/api/setup',{a:'cancel'});render()},
 wmake:async e=>{const m=e.dataset.v,j=await api('/api/setup',{a:'begin',make:m});if(!j.ok)return toast(j.msg);wiz({make:m,src:m==='custom'?'learned':'clone',step:'teach',name:''});poll()},
 wnewid:()=>wiz({step:'newid'}),
 wnewgo:async()=>{const j=await api('/api/setup',{a:'newid'});if(!j.ok)return toast(j.msg);wiz({src:'own',step:'connect'})},
 wsend:async()=>{const j=await api('/api/setup',{a:'pair'});if(!j.ok)return toast(j.msg);later('sending',R.wiz.make==='pred'?2800:1500,{step:'didc'})},
 wyes:()=>wiz({step:'test'}),
 wno:()=>wiz({step:'fail'}),
 wretry:()=>wiz({step:'connect'}),
 wretry2:()=>wiz({step:'teach',src:R.wiz.make==='custom'?'learned':'clone'}),
 wclone:()=>wiz({step:'teach',src:'clone'}),
 wlisten:async()=>{const L=R.wiz.learn,j=await api('/api/setup',{a:'learn',b:L.s<2?'START':'STOP'});if(!j.ok)return toast(j.msg);R.wiz.listening=true;render();setTimeout(poll,700);setTimeout(poll,2300)},
 wtaught:async()=>{const j=await api('/api/setup',{a:'clone'});if(!j.ok)return toast(j.msg);wiz(R.wiz.make==='custom'?{step:'how'}:{step:'test'})},
 whow:async e=>{const v=e.dataset.v;if(R.wiz.step==='how')return wiz({sp:v,step:'howstop'});R.wiz.pp=v;const j=await api('/api/setup',{a:'presses',start:R.wiz.sp,stop:v});if(!j.ok)return toast(j.msg);wiz({step:'test'})},
 wpress:async()=>{const sp=R.wiz.sp==='two'?'one':'two';await api('/api/setup',{a:'presses',start:sp,stop:R.wiz.pp||'one'});wiz({sp,step:'test'})},
 wtest:async()=>{const j=await api('/api/setup',{a:'test',b:'START'});if(!j.ok)return toast(j.msg);await poll();later('testing',pressTime(),{step:'didstart'})},
 wsyes:async()=>{await poll();if(S.cfg.detect!=='BLIND'&&!(R.hz>0))return wiz({step:'noac'});await api('/api/setup',{a:'test',b:'STOP'});later('stopping',2500,afterStop)},
 wblind:async()=>{await api('/api/set',{detect:'BLIND'});await api('/api/setup',{a:'test',b:'STOP'});later('stopping',2500,afterStop)},
 wsno:()=>wiz({step:'nostart'}),
 wback2:()=>wiz(R.wiz.make==='custom'||R.wiz.src!=='own'?{step:'teach'}:{step:'connect'}),
 wskip:()=>R.wiz.gi!=null?wizFinish():wiz({step:'name'}),
 wdone:()=>wizFinish(),
 tog:e=>need(()=>{const k=e.dataset.k;act('/api/set',{[k]:S.cfg[k]?0:1},'Saved')}),
 wifi:()=>need(()=>ask({title:'Home Wi-Fi',body:'Leave blank to keep using the box\'s own network. The box restarts to join it.',input:S.cfg.wifi_ssid,ph:'Network name',input2:'',ph2:'Password',input3:'',ph3:'Type the password again',show:1,ok:'Save'},(v,v2,v3)=>{if(v&&v2.length<8)return 'Wi-Fi passwords are at least 8 characters.';if(v2!==v3)return 'The two passwords don\'t match. Type them again.';act('/api/set',{wifi_ssid:v.trim(),wifi_pass:v2}).then(j=>{if(j.ok&&/Restart/.test(j.msg))restarting()})})),
 apw:()=>need(()=>ask({title:'Box Wi-Fi password',body:'For joining the box\'s own network. At least 8 characters. The box restarts, so join it again with the new password.',input:'',type:'password',ph:'New password',input2:'',ph2:'Type it again',show:1,ok:'Save'},(v,v2)=>{if((v||'').length<8)return 'Use at least 8 characters.';if(v==='generator')return 'Choose something other than the default.';if(v!==v2)return 'The two passwords don\'t match. Type them again.';act('/api/set',{ap_pass:v}).then(j=>{if(j.ok)restarting()})})),
 pin:()=>need(()=>ask({title:'New PIN',body:'4 to 8 digits.',input:'',type:'password',ph:'New PIN',input2:'',ph2:'Type it again',show:1,ok:'Save'},(v,v2)=>{if(!/^\d{4,8}$/.test(v))return 'Use 4 to 8 digits.';if(v!==v2)return 'The two PINs don\'t match. Type them again.';act('/api/set',{web_pin:v},'PIN changed')})),
 bname:()=>need(()=>ask({title:'Name of this box',body:'Also the name of its own Wi-Fi network. The box restarts.',input:S.cfg.name,ok:'Save'},v=>{v=(v||'').trim();if(!v)return 'Enter a name.';act('/api/set',{name:v.slice(0,20)}).then(j=>{if(j.ok)restarting()})})),
 tdef:()=>{const g=tgen();if(!g)return;act('/api/gen',{a:'timing',i:R.tg,cfg:MK[g.make].t},'Defaults put back')},
 bkdl:()=>need(()=>{const a=document.createElement('a');a.href='/api/backup';a.download='GenAutoStart_backup.json';document.body.appendChild(a);a.click();a.remove()}),
 bkfile:()=>need(()=>{if(!['IDLE','FAULT'].includes(R.st)){toast('Stop the generator first');return}const f=$('#bkf');f.value='';f.click()}),
 rst:e=>need(()=>{const v=e.dataset.v,t={hist:'Clear history?',set:'Reset settings?',all:'Factory reset?'}[v];ask({title:t,body:'Type RESET to confirm.',input:'',ph:'RESET',ok:'Reset',danger:1},x=>{if(x!=='RESET')return 'Type RESET in capitals.';act('/api/reset',{what:v}).then(j=>{if(j.ok&&v!=='hist')restarting()})})})
};
function restarting(){$('#offline').style.display='flex';$('#offmsg').textContent='The box is restarting. This page reconnects by itself.'}
document.addEventListener('click',e=>{const b=e.target.closest('[data-a]');if(!b||b.disabled)return;const f=A[b.dataset.a];if(f){e.preventDefault();f(b)}});
$('#view').addEventListener('toggle',e=>{if(e.target.id==='gdet')R.topen=e.target.open},true);
$('#view').addEventListener('change',e=>{
 const el=e.target;
 if(el.id==='bkf'&&el.files[0]){const file=el.files[0];file.text().then(txt=>{let d;try{d=JSON.parse(txt)}catch(x){toast("That file isn't a backup from this box");return}
  const n=d.profiles&&Array.isArray(d.profiles.list)?d.profiles.list.length:0;
  ask({title:'Restore this backup?',body:`${esc(file.name)} has ${n} generator${n===1?'':'s'}. Everything on this box is replaced, and it restarts.`,ok:'Restore',danger:1},()=>{act('/api/restore',txt).then(j=>{if(j.ok)restarting()})})});return}
 if(el.dataset.k2){const k=el.dataset.k2,v=/^\d+$/.test(el.value)?+el.value:el.value;act('/api/set',{[k]:v},'Saved');return}
 if(el.dataset.k){const k=el.dataset.k,x=+el.value,mn=+el.min,mx=+el.max;if(!(x>=mn&&x<=mx)){el.value=S.cfg[k];toast(`Use a number from ${mn} to ${mx}`);return}
  const send=k==='max_run_h'?{max_run_m:Math.round(x*60)}:k==='ex_int_h'?{ex_int_m:Math.round(x*60)}:k==='vbat_cal'?{vbat_cal:Math.round(x*1000)}:{[k]:Math.round(x)};act('/api/set',send,'Saved');return}
 if(el.dataset.tk&&tgen()){const k=el.dataset.tk,g=tgen(),sc=+el.dataset.sc||1,x=+el.value,mn=+el.min,mx=+el.max;if(!(x>=mn&&x<=mx)){el.value=g.t[k]/sc;toast(`Use a number from ${mn} to ${mx}`);return}
  act('/api/gen',{a:'timing',i:R.tg,cfg:{[k]:Math.round(x*sc)}},'Saved')}
});
$('#lockb').onclick=()=>{if(R.un){api('/api/logout',{}).then(()=>{R.un=false;poll();toast('Locked')})}else need(()=>{})};
addEventListener('hashchange',()=>{if(route()!=='gens'){R.gv=-1;if(R.wiz){api('/api/setup',{a:'cancel'});R.wiz=null}}render();scrollTo({top:0})});
let ht=0;setInterval(()=>{if(!document.hidden)poll();if(++ht%60===0)loadHist()},1000);
render();poll();
