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
        yml = """name: Bot
on:
  schedule:
{lines}
  workflow_dispatch:
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    env:
      GH_USER: ${{ github.repository_owner }}
      GH_REPO: {GH_REPO}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {{ python-version: '3.12' }}
      - run: |
          sudo apt-get update && sudo apt-get install -y xvfb ffmpeg
          pip install -r requirements.txt
          patchright install chromium --with-deps
      - run: |
          Xvfb :99 &
          export DISPLAY=:99
          python bot.py
""".replace("{lines}", lines).replace("{GH_REPO}", GH_REPO)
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
<html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bot</title>
<style>
*{box-sizing:border-box;margin:0}
body{font-family:system-ui;max-width:480px;margin:0 auto;padding:12px;background:#0a0a0a;color:#eee}
h1{font-size:1.1em;margin:10px 0}
.card{background:#151515;border-radius:12px;padding:14px;margin:10px 0}
.btn{background:#3b82f6;color:#fff;border:0;padding:10px 14px;border-radius:8px;font-size:.9em;cursor:pointer;margin:4px}
.btn.g{background:#22c55e}.btn.r{background:#ef4444}
.small{font-size:.75em;color:#888}
.line{display:flex;align-items:center;gap:2px;margin:12px 0;padding:8px 0;background:#1a1a1a;border-radius:8px;flex-wrap:wrap}
.line .h{flex:1;aspect-ratio:1;display:flex;align-items:center;justify-content:center;font-size:.65em;cursor:pointer;border-radius:4px;border:1px solid #333;min-width:20px}
.line .h.on{background:#3b82f6;color:#fff;border-color:#3b82f6}
</style></head><body>
<h1>🤖 MCrybar Vote Bot</h1>
<div class="card">
 <button class="btn g" onclick="run()">▶ Spustit hned</button>
</div>
<div class="card">
 <b>24h – klikni na hodinu (UTC)</b>
 <div class="line" id="L"></div>
 <div class="small">Modré = aktivní | Tmavé = < 2,5h od běhu</div>
</div>
<div class="card"><b>Historie</b><div id="hist" class="small"></div></div>
<script>
let SLOTS=[];
async function load(){
 const d=await (await fetch('/api/schedule')).json();
 SLOTS=d.slots;
 render();
 const h=await (await fetch('/api/history')).json();
 document.getElementById('hist').innerHTML=
  h.map(r=>`${r.created_at.slice(5,16)} ${r.status} ${r.conclusion||''}`).join('<br>')||'—';
}
function render(){
 const el=document.getElementById('L');el.innerHTML='';
 for(let h=0;h<24;h++){
  const d=document.createElement('div');
  d.className='h'+(SLOTS.includes(h)?' on':'');
  d.textContent=h;
  d.onclick=()=>toggle(h);
  el.appendChild(d);
 }
}
async function toggle(h){
 if(SLOTS.includes(h))SLOTS=SLOTS.filter(x=>x!==h);
 else SLOTS.push(h);
 SLOTS.sort();
 await fetch('/api/schedule',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slots:SLOTS})});
 render();
}
async function run(){
 const r=await fetch('/api/run',{method:'POST'});
 if(r.ok)alert('Spouštím…');else alert((await r.json()).err);
}
load();
</script></body></html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)   
