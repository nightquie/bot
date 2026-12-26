from flask import Flask, request, jsonify
import requests, json, os, base64
from datetime import datetime, timedelta

app = Flask(__name__)
GH_USER = os.environ["GH_USER"]
GH_REPO = os.environ["GH_REPO"]
TOKEN = os.environ["GH_TOKEN"]
GH = f"https://api.github.com/repos/{GH_USER}/{GH_REPO}"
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
        cfg["schedule"] = request.json["slots"]
        save_cfg(cfg)
        lines = "\n".join(
            f"    - cron: '0 {s:02d} * * *'" for s in request.json["slots"])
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
        return jsonify({"ok":1, "saved_at": datetime.utcnow().isoformat()})
    cfg = get_cfg()
    return jsonify({"slots": cfg.get("schedule", [])})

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
  --bg:#09090b;--surface:#111113;--card:#18181b;--border:#27272a;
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
.badge{font-size:.7em;background:var(--accent);padding:5px 12px;border-radius:20px;font-weight:700;letter-spacing:.3px}

/* Status */
.status{display:flex;align-items:center;gap:10px;padding:14px 16px;
  background:var(--card);border:1px solid var(--border);border-radius:var(--radius);
  margin-bottom:16px;font-size:.85em;font-weight:500}
.pulse{width:10px;height:10px;border-radius:50%;background:var(--green);
  animation:pulse 2s infinite;flex-shrink:0}
@keyframes pulse{0%,100%{box-shadow:0 0 0 0 var(--green)}50%{box-shadow:0 0 0 6px transparent}}
.status-time{margin-left:auto;font-size:.8em;color:var(--dim)}

/* Save indicator */
.save-ind{display:flex;align-items:center;gap:6px;font-size:.75em;
  color:var(--dim);margin-bottom:12px;padding:0 4px;
  opacity:0;transition:opacity .3s}
.save-ind.show{opacity:1}
.save-ind .check{color:var(--green);font-weight:700}

/* Button */
.btn{display:flex;align-items:center;justify-content:center;gap:10px;
  width:100%;padding:16px;border:0;border-radius:var(--radius);
  font-size:1em;font-weight:700;cursor:pointer;
  transition:transform .1s,opacity .2s;letter-spacing:-.2px}
.btn:active{transform:scale(.97)}
.btn:disabled{opacity:.5;pointer-events:none}
.btn-run{background:linear-gradient(135deg,var(--accent),var(--accent-light));color:#fff;
  box-shadow:0 4px 20px var(--accent)40}

/* Card */
.card{background:var(--card);border:1px solid var(--border);
  border-radius:var(--radius);padding:18px;margin-bottom:14px}
.card-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}
.card-title{font-size:.75em;font-weight:700;color:var(--muted);
  text-transform:uppercase;letter-spacing:1.2px}
.card-sub{font-size:.7em;color:var(--dim)}

/* Days */
.days{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;margin-bottom:14px}
.day-btn{padding:11px 0;border-radius:10px;border:1px solid var(--border);
  background:var(--bg);color:var(--dim);font-size:.78em;font-weight:700;
  cursor:pointer;text-align:center;transition:all .2s}
.day-btn.active{background:var(--accent);color:#fff;border-color:var(--accent);
  box-shadow:0 2px 12px var(--accent)50}

/* Quick */
.quick{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-bottom:14px}
.quick button{padding:10px 0;border-radius:10px;border:1px solid var(--border);
  background:var(--bg);color:var(--muted);font-size:.78em;font-weight:700;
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

/* History */
.hist-list{display:flex;flex-direction:column;gap:2px}
.hist-item{display:flex;align-items:center;gap:12px;padding:12px 0;
  border-bottom:1px solid var(--border);font-size:.85em;transition:background .2s}
.hist-item:last-child{border-bottom:0}
.hist-icon{width:32px;height:32px;border-radius:10px;display:flex;
  align-items:center;justify-content:center;font-size:1em;flex-shrink:0}
.hist-icon.ok{background:var(--green-bg);color:var(--green)}
.hist-icon.err{background:var(--red-bg);color:var(--red)}
.hist-icon.run{background:var(--amber-bg);color:var(--amber)}
.hist-info{flex:1}
.hist-info .time{font-weight:600;font-size:.95em}
.hist-info .detail{font-size:.75em;color:var(--dim);margin-top:2px}
.hist-dur{font-size:.7em;color:var(--dim);font-weight:600;
  background:var(--bg);padding:3px 8px;border-radius:6px}

/* Empty state */
.empty{text-align:center;padding:30px 0;color:var(--dim);font-size:.9em}
.empty-icon{font-size:2em;margin-bottom:8px;opacity:.5}

/* Toast */
.toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%) translateY(100px);
  background:var(--card);border:1px solid var(--border);padding:14px 24px;
  border-radius:var(--radius);font-size:.9em;font-weight:600;
  transition:transform .3s cubic-bezier(.4,0,.2,1);z-index:99;
  box-shadow:0 10px 40px rgba(0,0,0,.5);display:flex;align-items:center;gap:8px}
.toast.show{transform:translateX(-50%) translateY(0)}
.toast .icon{font-size:1.1em}

/* Spinner */
.spinner{width:16px;height:16px;border:2px solid var(--border);
  border-top-color:var(--accent);border-radius:50%;animation:spin .6s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
</style>
</head><body>

<header>
  <h1>MCrybar Vote</h1>
  <span class="badge" id="badge">0x/day</span>
</header>

<div class="status">
  <div class="pulse"></div>
  <span>Bot aktivní</span>
  <span class="status-time" id="lastRun">—</span>
</div>

<div class="save-ind" id="saveInd">
  <span class="check">✓</span>
  <span id="saveText">Uloženo</span>
</div>

<button class="btn btn-run" onclick="run()" id="runBtn">
  <span id="runIcon">▶</span> Spustit hlasování
</button>

<div class="card" style="margin-top:18px">
  <div class="card-header">
    <span class="card-title">Plánování</span>
    <span class="card-sub" id="slotCount">0 slotů</span>
  </div>
  <div class="days" id="days"></div>
  <div class="quick">
    <button onclick="quickSet(2)">2×</button>
    <button onclick="quickSet(4)">4×</button>
    <button onclick="quickSet(6)">6×</button>
    <button onclick="quickSet(8)">8×</button>
  </div>
  <div class="hours" id="hours"></div>
  <div style="margin-top:12px;font-size:.72em;color:var(--dim);text-align:center">
    UTC čas · Klikni na hodinu pro zapnutí
  </div>
</div>

<div class="card">
  <div class="card-header">
    <span class="card-title">Historie</span>
    <span class="card-sub" id="histCount"></span>
  </div>
  <div class="hist-list" id="hist"></div>
</div>

<div class="toast" id="toast"><span class="icon" id="toastIcon"></span><span id="toastMsg"></span></div>

<script>
let SLOTS=[];let DAY=0;let saving=false;
const DAYS=['Po','Út','St','Čt','Pá','So','Ne'];

async function load(){
  const d=await (await fetch('/api/schedule')).json();
  SLOTS=d.slots;
  updateBadge();
  renderDays();renderHours();
  loadHist();
}

function updateBadge(){
  document.getElementById('badge').textContent=SLOTS.length+'×/day';
  document.getElementById('slotCount').textContent=SLOTS.length+' slotů';
}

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
    const dur=r.created_at&&r.updated_at?fmtDur(r.created_at,r.updated_at):'';
    return '<div class="hist-item">'
      +'<div class="hist-icon '+cls+'">'+icon+'</div>'
      +'<div class="hist-info"><div class="time">'+t+'</div>'
      +'<div class="detail">'+(r.conclusion||r.status)+'</div></div>'
      +(dur?'<div class="hist-dur">'+dur+'</div>':'')
      +'</div>';
  }).join('');
  // last run
  const last=h[0];
  document.getElementById('lastRun').textContent=
    'Poslední: '+last.created_at.slice(5,16).replace('T',' ');
}

function fmtDur(a,b){
  const ms=new Date(b)-new Date(a);
  const s=Math.floor(ms/1000);
  if(s<60)return s+'s';
  return Math.floor(s/60)+'m '+(s%60)+'s';
}

function renderDays(){
  document.getElementById('days').innerHTML=DAYS.map((d,i)=>
    '<div class="day-btn '+(i===DAY?'active':'')+'" onclick="setDay('+i+')">'+d+'</div>'
  ).join('');
}
function setDay(i){DAY=i;renderDays();renderHours();}

function renderHours(){
  const el=document.getElementById('hours');el.innerHTML='';
  for(let h=0;h<24;h++){
    const d=document.createElement('div');
    d.className='hour-cell'+(SLOTS.includes(h)?' on':'');
    d.textContent=h;
    d.onclick=()=>toggleHour(h);
    el.appendChild(d);
  }
}

async function toggleHour(h){
  if(saving)return;
  if(SLOTS.includes(h))SLOTS=SLOTS.filter(x=>x!==h);
  else SLOTS.push(h);
  SLOTS.sort();
  await doSave();
}

async function quickSet(n){
  if(saving)return;
  const step=Math.floor(24/n);SLOTS=[];
  for(let i=0;i<n;i++)SLOTS.push(i*step);
  await doSave();
  showToast('✓',''+n+'× denně nastaveno');
}

async function doSave(){
  saving=true;
  const old=SLOTS.slice();
  await fetch('/api/schedule',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({slots:SLOTS})});
  saving=false;
  renderHours();updateBadge();
  showSaved();
}

function showSaved(){
  const el=document.getElementById('saveInd');
  document.getElementById('saveText').textContent='Uloženo v '+new Date().toLocaleTimeString('cs-CZ',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  el.classList.add('show');
  setTimeout(()=>el.classList.remove('show'),3000);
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
