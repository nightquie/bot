from flask import Flask, request, jsonify
import requests, json, os, base64
from datetime import datetime, timedelta

app = Flask(__name__)
GH_USER = os.environ["GH_USER"]
GH_REPO = os.environ["GH_REPO"]
TOKEN = os.environ["GH_TOKEN"]
GH = f"httpsapi.github.com/repos/{GH_USER}/{GH_REPO}"
H = {"Authorization": f"token {TOKEN}", "Accept": "application/vnd.github+json"}
MIN_GAP = 150

def get_cfg():
    r = requests.get(
        f"https://raw.githubusercontent.com/{GH_USER}/{GH_REPO}/main/config.json")
    return r.json()

def save_cfg(cfg):
    c = base64.b64encode(json.dumps(cfg, indent=2).encode()).decode()
    requests.put(f"{GH}/contents/config.json", headers=H,
                 json={"message":"upd","content":c})

def last_run():
    d = requests.get(f"{GH}/actions/runs?status=success&per_page=1",
                     headers=H).json()
    runs = d.get("workflow_runs", [])
    return datetime.fromisoformat(runs[0]["updated_at"].replace("Z","")) if runs else None

def gap_ok(dt):
    lr = last_run()
    return True if not lr else abs((dt-lr).total_seconds()) >= MIN_GAP*60

@app.route("/api/run", methods=["POST"])
def run():
    if not gap_ok(datetime.utcnow()):
        return jsonify({"err":"Mezera < 2,5h – zkus později"}), 429
    requests.post(f"{GH}/actions/workflows/bot.yml/dispatches",
                  headers=H, json={"ref":"main"})
    return jsonify({"ok":1})

@app.route("/api/schedule", methods=["GET","POST"])
def sched():
    if request.method == "POST":
        cfg = get_cfg()
        cfg["days"] = request.json["days"]
        save_cfg(cfg)
        # Generate cron entries per day
        cron_lines = []
        day_map = {"mon":1,"tue":2,"wed":3,"thu":4,"fri":5,"sat":6,"sun":0}
        for day, hours in request.json["days"].items():
            for h in hours:
                cron_lines.append(f"    - cron: '0 {h:02d} * * {day_map[day]}'")
        lines = "\n".join(cron_lines) if cron_lines else "    - cron: '0 6 * * *'"
        yml = (
            "name: Bot\n"
            "on:\n"
            "  schedule:\n"
            + lines + "\n"
            "  workflow_dispatch:\n"
            "jobs:\n"
            "  run:\n"
            "    runs-on: ubuntu-latest\n"
            "    timeout-minutes: 15\n"
            "    env:\n"
            "      GH_USER: ${{ github.repository_owner }}\n"
            f"      GH_REPO: {GH_REPO}\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - uses: actions/setup-python@v5\n"
            "        with:\n"
            "          python-version: '3.12'\n"
            "      - run: |\n"
            "          sudo apt-get update && sudo apt-get install -y xvfb ffmpeg\n"
            "          pip install -r requirements.txt\n"
            "          patchright install chromium --with-deps\n"
            "      - run: |\n"
            "          Xvfb :99 &\n"
            "          export DISPLAY=:99\n"
            "          python bot.py\n"
        )
        c = base64.b64encode(yml.encode()).decode()
        requests.put(f"{GH}/contents/.github/workflows/bot.yml",
                     headers=H, json={"message":"upd","content":c})
        return jsonify({"ok":1})
    cfg = get_cfg()
    return jsonify({"days": cfg.get("days", {
        "mon":[6,12,18,23],"tue":[6,12,18,23],"wed":[6,12,18,23],
        "thu":[6,12,18,23],"fri":[6,12,18,23],"sat":[6,12,18,23],"sun":[6,12,18,23]
    })})

@app.route("/api/history")
def hist():
    d = requests.get(f"{GH}/actions/runs?per_page=20", headers=H).json()
    return jsonify(d.get("workflow_runs", [])[:20])

@app.route("/")
def ui():
    return """<!DOCTYPE html>
<html><head>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>MCrybar Vote</title>
<style>
:root{
  --bg:#09090b;--card:#18181b;--border:#27272a;
  --text:#fafafa;--muted:#a1a1aa;--dim:#52525b;
  --accent:#6366f1;--accent-light:#818cf8;
  --green:#22c55e;--green-bg:#22c55e15;
  --red:#ef4444;--red-bg:#ef444415;
  --amber:#f59e0b;--amber-bg:#f59e0b15;
  --radius:14px;
}
*{box-sizing:border-box;margin:0;padding:0}
body{
  font-family:-apple-system,BlinkMacSystemFont,'SF Pro Display','Segoe UI',Roboto,sans-serif;
  background:var(--bg);color:var(--text);max-width:400px;margin:0 auto;
  padding:20px 16px 60px;-webkit-tap-highlight-color:transparent;
  -webkit-font-smoothing:antialiased;
}
header{display:flex;align-items:center;justify-content:space-between;margin-bottom:24px}
header h1{font-size:1.4em;font-weight:800;letter-spacing:-.8px}
.badge{font-size:.7em;background:var(--accent);padding:5px 12px;border-radius:20px;font-weight:700}
.status{display:flex;align-items:center;gap:10px;padding:14px 16px;
  background:var(--card);border:1px solid var(--border);border-radius:var(--radius);
  margin-bottom:16px;font-size:.85em;font-weight:500}
.pulse{width:10px;height:10px;border-radius:50%;background:var(--green);
  animation:pulse 2s infinite;flex-shrink:0}
@keyframes pulse{0%,100%{box-shadow:0 0 0 0 var(--green)}50%{box-shadow:0 0 0 6px transparent}}
.status-time{margin-left:auto;font-size:.8em;color:var(--dim)}
.save-ind{display:flex;align-items:center;gap:6px;font-size:.75em;
  color:var(--dim);margin-bottom:12px;padding:0 4px;opacity:0;transition:opacity .3s}
.save-ind.show{opacity:1}
.save-ind .check{color:var(--green);font-weight:700}
.btn{display:flex;align-items:center;justify-content:center;gap:10px;
  width:100%;padding:16px;border:0;border-radius:var(--radius);
  font-size:1em;font-weight:700;cursor:pointer;
  transition:transform .1s,opacity .2s}
.btn:active{transform:scale(.97)}
.btn:disabled{opacity:.5;pointer-events:none}
.btn-run{background:linear-gradient(135deg,var(--accent),var(--accent-light));color:#fff;
  box-shadow:0 4px 20px var(--accent)40}
.card{background:var(--card);border:1px solid var(--border);
  border-radius:var(--radius);padding:18px;margin-bottom:14px}
.card-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}
.card-title{font-size:.75em;font-weight:700;color:var(--muted);
  text-transform:uppercase;letter-spacing:1.2px}
.card-sub{font-size:.7em;color:var(--dim)}
/* Day tabs */
.days{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;margin-bottom:14px}
.day-btn{padding:11px 0;border-radius:10px;border:1px solid var(--border);
  background:var(--bg);color:var(--dim);font-size:.78em;font-weight:700;
  cursor:pointer;text-align:center;transition:all .2s;position:relative}
.day-btn.active{background:var(--accent);color:#fff;border-color:var(--accent);
  box-shadow:0 2px 12px var(--accent)50}
.day-btn .dot{position:absolute;top:4px;right:4px;width:6px;height:6px;
  border-radius:50%;background:var(--green);opacity:0}
.day-btn.has-slots .dot{opacity:1}
/* Quick presets */
.quick{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin-bottom:14px}
.quick button{padding:10px 0;border-radius:10px;border:1px solid var(--border);
  background:var(--bg);color:var(--muted);font-size:.75em;font-weight:700;
  cursor:pointer;transition:all .2s}
.quick button:active{background:var(--accent);color:#fff;border-color:var(--accent)}
/* Hours */
.hours{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}
.hour-cell{aspect-ratio:1;display:flex;align-items:center;justify-content:center;
  border-radius:10px;border:1px solid var(--border);background:var(--bg);
  font-size:.8em;font-weight:600;cursor:pointer;transition:all .15s;color:var(--dim)}
.hour-cell.on{background:var(--accent);color:#fff;border-color:var(--accent);
  box-shadow:0 2px 10px var(--accent)40}
.hour-cell:active{transform:scale(.9)}
/* Calendar */
.cal-nav{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}
.cal-nav button{background:var(--bg);border:1px solid var(--border);color:var(--text);
  width:36px;height:36px;border-radius:10px;font-size:1.2em;cursor:pointer;
  display:flex;align-items:center;justify-content:center}
.cal-nav span{font-weight:700;font-size:.95em}
.cal-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:4px}
.cal-grid .hd{text-align:center;font-size:.7em;font-weight:700;color:var(--dim);
  padding:6px 0}
.cal-grid .cd{aspect-ratio:1;display:flex;align-items:center;justify-content:center;
  font-size:.75em;border-radius:8px;background:var(--bg);color:var(--dim);
  border:1px solid transparent;position:relative}
.cal-grid .cd.today{border-color:var(--accent);color:var(--text);font-weight:700}
.cal-grid .cd.has-vote::after{content:'';position:absolute;bottom:4px;left:50%;
  transform:translateX(-50%);width:5px;height:5px;border-radius:50%;background:var(--green)}
.cal-grid .cd.empty{background:transparent;border-color:transparent}
/* History */
.hist-item{display:flex;align-items:center;gap:12px;padding:12px 0;
  border-bottom:1px solid var(--border);font-size:.85em}
.hist-item:last-child{border-bottom:0}
.hist-icon{width:32px;height:32px;border-radius:10px;display:flex;
  align-items:center;justify-content:center;font-size:1em;flex-shrink:0}
.hist-icon.ok{background:var(--green-bg);color:var(--green)}
.hist-icon.err{background:var(--red-bg);color:var(--red)}
.hist-icon.run{background:var(--amber-bg);color:var(--amber)}
.hist-info{flex:1}
.hist-info .time{font-weight:600;font-size:.95em}
.hist-info .rel{font-size:.75em;color:var(--dim);margin-top:1px}
.hist-dur{font-size:.7em;color:var(--dim);font-weight:600;
  background:var(--bg);padding:3px 8px;border-radius:6px}
.empty{text-align:center;padding:30px 0;color:var(--dim);font-size:.9em}
.empty-icon{font-size:2em;margin-bottom:8px;opacity:.5}
.toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%) translateY(100px);
  background:var(--card);border:1px solid var(--border);padding:14px 24px;
  border-radius:var(--radius);font-size:.9em;font-weight:600;
  transition:transform .3s cubic-bezier(.4,0,.2,1);z-index:99;
  box-shadow:0 10px 40px rgba(0,0,0,.5);display:flex;align-items:center;gap:8px}
.toast.show{transform:translateX(-50%) translateY(0)}
.spinner{width:16px;height:16px;border:2px solid var(--border);
  border-top-color:var(--accent);border-radius:50%;animation:spin .6s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
</style>
</head><body>

<header><h1>MCrybar Vote</h1><span class="badge" id="badge">0×</span></header>

<div class="status">
  <div class="pulse"></div>
  <span>Bot aktivní</span>
  <span class="status-time" id="lastRun">—</span>
</div>

<div class="save-ind" id="saveInd">
  <span class="check">✓</span><span id="saveText">Uloženo</span>
</div>

<button class="btn btn-run" onclick="run()" id="runBtn">
  <span id="runIcon">▶</span> Spustit hlasování
</button>

<div class="card" style="margin-top:18px">
  <div class="card-header">
    <span class="card-title">Denní plán</span>
    <span class="card-sub" id="slotCount">0 slotů</span>
  </div>
  <div class="days" id="days"></div>
  <div class="quick">
    <button onclick="quickSet(0)">Vyp</button>
    <button onclick="quickSet(2)">2×</button>
    <button onclick="quickSet(4)">4×</button>
    <button onclick="quickSet(6)">6×</button>
    <button onclick="quickSet(8)">8×</button>
  </div>
  <div class="hours" id="hours"></div>
  <div style="margin-top:12px;font-size:.72em;color:var(--dim);text-align:center">
    UTC · Klikni na hodinu · Presety aplikuje na vybraný den
  </div>
</div>

<div class="card">
  <div class="card-header">
    <span class="card-title">Kalendář</span>
    <span class="card-sub">● = hlasování</span>
  </div>
  <div class="cal-nav">
    <button onclick="calNav(-1)">‹</button>
    <span id="calTitle"></span>
    <button onclick="calNav(1)">›</button>
  </div>
  <div class="cal-grid" id="calGrid"></div>
</div>

<div class="card">
  <div class="card-header">
    <span class="card-title">Historie</span>
    <span class="card-sub" id="histCount"></span>
  </div>
  <div id="hist"></div>
</div>

<div class="toast" id="toast"><span id="toastIcon"></span><span id="toastMsg"></span></div>

<script>
let DAYS_DATA={mon:[],tue:[],wed:[],thu:[],fri:[],sat:[],sun:[]};
let CUR_DAY='mon';
let CAL_Y=2026,CAL_M=11;
const DAY_KEYS=['mon','tue','wed','thu','fri','sat','sun'];
const DAY_NAMES=['Po','Út','St','Čt','Pá','So','Ne'];
const MONTHS=['Leden','Únor','Březen','Duben','Květen','Červen','Červenec','Srpen','Září','Říjen','Listopad','Prosinec'];
let saving=false;

async function load(){
  const d=await (await fetch('/api/schedule')).json();
  DAYS_DATA=d.days;
  updateAll();
  renderDays();renderHours();renderCal();
  loadHist();
}

function updateAll(){
  let total=0;
  for(const k of DAY_KEYS) total+=DAYS_DATA[k].length;
  document.getElementById('badge').textContent=total+'×/týd';
  document.getElementById('slotCount').textContent=total+' slotů/týd';
}

function renderDays(){
  const el=document.getElementById('days');
  el.innerHTML=DAY_KEYS.map((k,i)=>{
    const has=DAYS_DATA[k].length>0;
    return '<div class="day-btn '+(k===CUR_DAY?'active':'')+(has?' has-slots':'')+'" onclick="setDay(\''+k+'\')">'
      +DAY_NAMES[i]+'<div class="dot"></div></div>';
  }).join('');
}

function setDay(k){
  CUR_DAY=k;renderDays();renderHours();
}

function renderHours(){
  const el=document.getElementById('hours');el.innerHTML='';
  const slots=DAYS_DATA[CUR_DAY];
  for(let h=0;h<24;h++){
    const d=document.createElement('div');
    d.className='hour-cell'+(slots.includes(h)?' on':'');
    d.textContent=h;
    d.onclick=()=>toggleHour(h);
    el.appendChild(d);
  }
}

async function toggleHour(h){
  if(saving)return;
  const arr=DAYS_DATA[CUR_DAY];
  if(arr.includes(h))arr.splice(arr.indexOf(h),1);
  else arr.push(h);
  arr.sort((a,b)=>a-b);
  await doSave();
}

async function quickSet(n){
  if(saving)return;
  const arr=DAYS_DATA[CUR_DAY];
  arr.length=0;
  if(n>0){const step=Math.floor(24/n);for(let i=0;i<n;i++)arr.push(i*step);}
  await doSave();
  showToast('✓',DAY_NAMES[DAY_KEYS.indexOf(CUR_DAY)]+': '+n+'× nastaveno');
}

async function doSave(){
  saving=true;
  await fetch('/api/schedule',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({days:DAYS_DATA})});
  saving=false;
  renderDays();renderHours();renderCal();updateAll();
  showSaved();
}

function showSaved(){
  const el=document.getElementById('saveInd');
  document.getElementById('saveText').textContent='Uloženo '+new Date().toLocaleTimeString('cs-CZ',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  el.classList.add('show');
  setTimeout(()=>el.classList.remove('show'),3000);
}

// Calendar
function calNav(dir){
  CAL_M+=dir;
  if(CAL_M<0){CAL_M=11;CAL_Y--;}
  if(CAL_M>11){CAL_M=0;CAL_Y++;}
  renderCal();
}

function renderCal(){
  document.getElementById('calTitle').textContent=MONTHS[CAL_M]+' '+CAL_Y;
  const el=document.getElementById('calGrid');
  const first=new Date(CAL_Y,CAL_M,1).getDay();
  const dim=new Date(CAL_Y,CAL_M+1,0).getDate();
  const today=new Date();
  let html=['Po','Út','St','Čt','Pá','So','Ne'].map(d=>'<div class="hd">'+d+'</div>').join('');
  for(let i=0;i<first;i++) html+='<div class="cd empty"></div>';
  for(let d=1;d<=dim;d++){
    const dt=new Date(CAL_Y,CAL_M,d);
    const dow=DAY_KEYS[(dt.getDay()+6)%7];
    const hasVote=DAYS_DATA[dow].length>0;
    const isToday=(dt.toDateString()===today.toDateString());
    html+='<div class="cd'+(isToday?' today':'')+(hasVote?' has-vote':'')+'">'+d+'</div>';
  }
  el.innerHTML=html;
}

// History with relative time
async function loadHist(){
  const h=await (await fetch('/api/history')).json();
  const el=document.getElementById('hist');
  document.getElementById('histCount').textContent=h.length+' běhů';
  if(!h.length){
    el.innerHTML='<div class="empty"><div class="empty-icon">📋</div>Zatím žádné běhy</div>';
    return;
  }
  el.innerHTML=h.map(r=>{
    const icon=r.conclusion==='success'?'✓':(r.status==='in_progress'?'⏳':'✕');
    const cls=r.conclusion==='success'?'ok':(r.status==='in_progress'?'run':'err');
    const t=r.created_at.slice(5,16).replace('T',' ');
    const rel=relTime(r.created_at);
    const dur=r.updated_at?fmtDur(r.created_at,r.updated_at):'';
    return '<div class="hist-item">'
      +'<div class="hist-icon '+cls+'">'+icon+'</div>'
      +'<div class="hist-info"><div class="time">'+t+'</div>'
      +'<div class="rel">'+rel+'</div></div>'
      +(dur?'<div class="hist-dur">'+dur+'</div>':'')
      +'</div>';
  }).join('');
  document.getElementById('lastRun').textContent='Poslední: '+relTime(h[0].created_at);
}

function relTime(iso){
  const d=new Date(iso);
  const now=new Date();
  const s=Math.floor((now-d)/1000);
  if(s<60)return 'před '+s+'s';
  const m=Math.floor(s/60);
  if(m<60)return 'před '+m+' min';
  const h=Math.floor(m/60);
  if(h<24)return 'před '+h+' h';
  const days=Math.floor(h/24);
  if(days<7)return 'před '+days+' d';
  const w=Math.floor(days/7);
  if(w<5)return 'před '+w+' týdny';
  return 'před '+Math.floor(days/30)+' měs.';
}

function fmtDur(a,b){
  const ms=new Date(b)-new Date(a);
  const s=Math.floor(ms/1000);
  if(s<60)return s+'s';
  return Math.floor(s/60)+'m '+(s%60)+'s';
}

async function run(){
  const btn=document.getElementById('runBtn');
  const icon=document.getElementById('runIcon');
  btn.disabled=true;icon.innerHTML='<div class="spinner"></div>';
  const r=await fetch('/api/run',{method:'POST'});
  btn.disabled=false;icon.textContent='▶';
  if(r.ok){showToast('🚀','Hlasování se spouští…');setTimeout(loadHist,3000);}
  else{const d=await r.json();showToast('⚠️',d.err);}
}

function showToast(icon,msg){
  document.getElementById('toastIcon').textContent=icon;
  document.getElementById('toastMsg').textContent=msg;
  const t=document.getElementById('toast');
  t.classList.add('show');
  setTimeout(()=>t.classList.remove('show'),3000);
}

load();
</script>
</body></html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)   
