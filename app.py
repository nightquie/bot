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
        return jsonify({"err":"Mezera < 2,5h"}), 429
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
        return jsonify({"ok":1})
    cfg = get_cfg()
    return jsonify({"slots": cfg.get("schedule", [])})

@app.route("/api/history")
def hist():
    d = requests.get(f"{GH}/actions/runs?per_page=10", headers=H).json()
    return jsonify(d.get("workflow_runs", [])[:10])

@app.route("/")
def ui():
    return """<!DOCTYPE html>
<html><head>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>MCrybar Vote</title>
<style>
:root{--bg:#09090b;--card:#18181b;--border:#27272a;--text:#fafafa;--muted:#71717a;--accent:#6366f1;--green:#22c55e;--red:#ef4444;--amber:#f59e0b}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:var(--bg);color:var(--text);max-width:420px;margin:0 auto;padding:16px 16px 40px;-webkit-tap-highlight-color:transparent}
header{display:flex;align-items:center;justify-content:space-between;margin-bottom:20px}
header h1{font-size:1.3em;font-weight:700;letter-spacing:-.5px}
header .badge{font-size:.7em;background:var(--accent);padding:4px 10px;border-radius:20px;font-weight:600}
.card{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:16px;margin-bottom:12px}
.card-title{font-size:.8em;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:1px;margin-bottom:12px}
.btn{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;padding:14px;border:0;border-radius:12px;font-size:1em;font-weight:600;cursor:pointer;transition:transform .1s}
.btn:active{transform:scale(.97)}
.btn-success{background:var(--green);color:#000}
.days{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin-bottom:12px}
.day-btn{padding:10px 0;border-radius:10px;border:1px solid var(--border);background:var(--bg);color:var(--muted);font-size:.8em;font-weight:600;cursor:pointer;text-align:center;transition:all .15s}
.day-btn.active{background:var(--accent);color:#fff;border-color:var(--accent)}
.hours{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}
.hour-cell{aspect-ratio:1;display:flex;align-items:center;justify-content:center;border-radius:10px;border:1px solid var(--border);background:var(--bg);font-size:.8em;font-weight:500;cursor:pointer;transition:all .15s;color:var(--muted)}
.hour-cell.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.quick{display:flex;gap:8px;margin-bottom:12px}
.quick button{flex:1;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.8em;font-weight:600;cursor:pointer;transition:all .15s}
.quick button:active{background:var(--accent);color:#fff}
.hist-item{display:flex;align-items:center;gap:10px;padding:10px 0;border-bottom:1px solid var(--border);font-size:.85em}
.hist-item:last-child{border-bottom:0}
.dot{width:8px;height:8px;border-radius:50%;flex-shrink:0}
.dot.ok{background:var(--green)}.dot.err{background:var(--red)}.dot.run{background:var(--amber)}
.hist-time{color:var(--muted);font-size:.9em}
.status-bar{display:flex;align-items:center;gap:8px;padding:12px 16px;background:var(--card);border:1px solid var(--border);border-radius:12px;margin-bottom:12px;font-size:.85em}
.pulse{width:10px;height:10px;border-radius:50%;background:var(--green);animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%) translateY(80px);background:var(--card);border:1px solid var(--border);padding:12px 20px;border-radius:12px;font-size:.9em;font-weight:500;transition:transform .3s;z-index:99}
.toast.show{transform:translateX(-50%) translateY(0)}
</style>
</head><body>
<header><h1>MCrybar Vote</h1><span class="badge" id="badge">4x/day</span></header>
<div class="status-bar"><div class="pulse"></div><span>Bot aktivni – GitHub Actions</span></div>
<button class="btn btn-success" onclick="run()" id="runBtn">&#9654; Spustit hlasovani</button>
<div class="card" style="margin-top:16px">
<div class="card-title">Planovani</div>
<div class="days" id="days"></div>
<div class="quick">
<button onclick="quickSet(2)">2x/den</button>
<button onclick="quickSet(4)">4x/den</button>
<button onclick="quickSet(6)">6x/den</button>
<button onclick="quickSet(8)">8x/den</button>
</div>
<div class="hours" id="hours"></div>
<div style="margin-top:10px;font-size:.75em;color:var(--muted)">UTC cas | Klikni na hodinu</div>
</div>
<div class="card"><div class="card-title">Historie</div><div id="hist"></div></div>
<div class="toast" id="toast"></div>
<script>
let SLOTS=[];let DAY=0;
const DAYS=['Po','Ut','St','Ct','Pa','So','Ne'];
async function load(){
 const d=await (await fetch('/api/schedule')).json();
 SLOTS=d.slots;
 document.getElementById('badge').textContent=SLOTS.length+'x/day';
 renderDays();renderHours();
 const h=await (await fetch('/api/history')).json();
 const el=document.getElementById('hist');
 el.innerHTML=h.length?h.map(r=>{
  const cls=r.conclusion==='success'?'ok':(r.status==='in_progress'?'run':'err');
  return '<div class="hist-item"><div class="dot '+cls+'"></div><span>'+r.created_at.slice(5,16).replace('T',' ')+'</span><span class="hist-time">'+(r.conclusion||r.status)+'</span></div>';
 }).join(''):'<div class="hist-item"><span class="hist-time">Zatim zadne behy</span></div>';
}
function renderDays(){
 const el=document.getElementById('days');
 el.innerHTML=DAYS.map((d,i)=>'<div class="day-btn '+(i===DAY?'active':'')+'" onclick="setDay('+i+')">'+d+'</div>').join('');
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
 if(SLOTS.includes(h))SLOTS=SLOTS.filter(x=>x!==h);
 else SLOTS.push(h);
 SLOTS.sort();
 await save();renderHours();
 document.getElementById('badge').textContent=SLOTS.length+'x/day';
}
async function quickSet(n){
 const step=Math.floor(24/n);SLOTS=[];
 for(let i=0;i<n;i++)SLOTS.push(i*step);
 await save();renderHours();
 document.getElementById('badge').textContent=n+'x/day';
 toast(n+'x denne nastaveno');
}
async function save(){
 await fetch('/api/schedule',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slots:SLOTS})});
}
async function run(){
 const btn=document.getElementById('runBtn');
 btn.textContent='Spoustim...';btn.disabled=true;
 const r=await fetch('/api/run',{method:'POST'});
 btn.textContent='\\u25B6 Spustit hlasovani';btn.disabled=false;
 if(r.ok)toast('Hlasovani spousti...');else toast((await r.json()).err);
}
function toast(msg){
 const t=document.getElementById('toast');
 t.textContent=msg;t.classList.add('show');
 setTimeout(()=>t.classList.remove('show'),2500);
}
load();
</script>
</body></html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)   
