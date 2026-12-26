from flask import Flask, request, jsonify
import requests, json, os, base64
from datetime import datetime, timedelta

app = Flask(__name__)
GH_USER = os.environ["GH_USER"]
GH_REPO = os.environ["GH_REPO"]
TOKEN = os.environ["GH_TOKEN"]
GH = "https://api.github.com/repos/" + GH_USER + "/" + GH_REPO
H = {"Authorization": "token " + TOKEN, "Accept": "application/vnd.github+json"}
MIN_GAP = 150

DEFAULT_DAYS = {
    "mon":[6,12,18,23],"tue":[6,12,18,23],"wed":[6,12,18,23],
    "thu":[6,12,18,23],"fri":[6,12,18,23],"sat":[6,12,18,23],"sun":[6,12,18,23]
}

def get_file_sha(path):
    try:
        r = requests.get(GH + "/contents/" + path, headers=H, timeout=30)
        if r.status_code != 200:
            return None
        return r.json().get("sha")
    except Exception:
        return None

def get_cfg():
    try:
        r = requests.get(GH + "/contents/config.json", headers=H, timeout=30)
        if r.status_code != 200:
            return {"sites": [], "days": DEFAULT_DAYS}
        data = r.json()
        if "content" not in data:
            return {"sites": [], "days": DEFAULT_DAYS}
        return json.loads(base64.b64decode(data["content"]))
    except Exception:
        return {"sites": [], "days": DEFAULT_DAYS}

def save_cfg(cfg):
    c = base64.b64encode(json.dumps(cfg, indent=2).encode()).decode()
    sha = get_file_sha("config.json")
    payload = {"message":"upd","content":c}
    if sha:
        payload["sha"] = sha
    r = requests.put(GH + "/contents/config.json", headers=H,
                     json=payload, timeout=30)
    if r.status_code >= 400:
        raise Exception("Save failed: " + str(r.status_code) + " " + r.text[:100])

def last_run():
    d = requests.get(GH + "/actions/runs?status=success&per_page=1",
                     headers=H, timeout=30).json()
    runs = d.get("workflow_runs", [])
    return datetime.fromisoformat(runs[0]["updated_at"].replace("Z","")) if runs else None

def gap_ok(dt):
    lr = last_run()
    return True if not lr else abs((dt-lr).total_seconds()) >= MIN_GAP*60

@app.route("/api/run", methods=["POST"])
def run():
    if not gap_ok(datetime.utcnow()):
        return jsonify({"err":"Mezera < 2,5h"}), 429
    requests.post(GH + "/actions/workflows/bot.yml/dispatches",
                  headers=H, json={"ref":"main"})
    return jsonify({"ok":1})

@app.route("/api/schedule", methods=["GET","POST"])
def sched():
    if request.method == "POST":
        try:
            cfg = get_cfg()
            cfg["days"] = request.json["days"]
            save_cfg(cfg)
        except Exception as e:
            return jsonify({"err":"Ulozeni selhalo: " + str(e)}), 500
        day_map = {"mon":"1","tue":"2","wed":"3","thu":"4","fri":"5","sat":"6","sun":"0"}
        cron_lines = []
        for day, hours in request.json["days"].items():
            for h in hours:
                cron_lines.append("    - cron: '0 " + str(h).zfill(2) + " * * " + day_map[day] + "'")
        lines = "\n".join(cron_lines) if cron_lines else "    - cron: '0 6 * * *'"
        yml = ""
        yml += "name: Bot\n"
        yml += "on:\n"
        yml += "  schedule:\n"
        yml += lines + "\n"
        yml += "  workflow_dispatch:\n"
        yml += "jobs:\n"
        yml += "  run:\n"
        yml += "    runs-on: ubuntu-latest\n"
        yml += "    timeout-minutes: 15\n"
        yml += "    env:\n"
        yml += "      GH_USER: ${{ github.repository_owner }}\n"
        yml += "      GH_REPO: " + GH_REPO + "\n"
        yml += "      GH_TOKEN: ${{ secrets.GH_TOKEN }}\n"
        yml += "    steps:\n"
        yml += "      - uses: actions/checkout@v4\n"
        yml += "      - uses: actions/setup-python@v5\n"
        yml += "        with:\n"
        yml += "          python-version: '3.12'\n"
        yml += "      - run: |\n"
        yml += "          sudo apt-get update && sudo apt-get install -y xvfb ffmpeg\n"
        yml += "          pip install -r requirements.txt\n"
        yml += "          patchright install chromium --with-deps\n"
        yml += "      - run: |\n"
        yml += "          Xvfb :99 &\n"
        yml += "          export DISPLAY=:99\n"
        yml += "          python bot.py\n"
        c = base64.b64encode(yml.encode()).decode()
        sha = get_file_sha(".github/workflows/bot.yml")
        payload = {"message":"upd","content":c}
        if sha:
            payload["sha"] = sha
        requests.put(GH + "/contents/.github/workflows/bot.yml",
                     headers=H, json=payload, timeout=30)
        return jsonify({"ok":1})
    cfg = get_cfg()
    return jsonify({"days": cfg.get("days", DEFAULT_DAYS)})

@app.route("/api/history")
def hist():
    d = requests.get(GH + "/actions/runs?per_page=20", headers=H, timeout=30).json()
    return jsonify(d.get("workflow_runs", [])[:20])

@app.route("/api/vote-history")
def vote_hist():
    try:
        r = requests.get(GH + "/contents/vote_history.json", headers=H, timeout=30)
        if r.status_code != 200:
            return jsonify([])
        data = r.json()
        if "content" not in data:
            return jsonify([])
        return jsonify(json.loads(base64.b64decode(data["content"])))
    except Exception:
        return jsonify([])

@app.route("/")
def ui():
    return """<!DOCTYPE html>
<html><head>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>MCrybar Vote</title>
<style>
:root{--bg:#09090b;--card:#18181b;--border:#27272a;--text:#fafafa;--muted:#a1a1aa;--dim:#52525b;--accent:#6366f1;--accent-light:#818cf8;--green:#22c55e;--green-bg:#22c55e15;--red:#ef4444;--red-bg:#ef444415;--amber:#f59e0b;--amber-bg:#f59e0b15;--radius:14px}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:var(--bg);color:var(--text);max-width:400px;margin:0 auto;padding:20px 16px 60px;-webkit-tap-highlight-color:transparent}
header{display:flex;align-items:center;justify-content:space-between;margin-bottom:24px}
header h1{font-size:1.4em;font-weight:800;letter-spacing:-.8px}
.badge{font-size:.7em;background:var(--accent);padding:5px 12px;border-radius:20px;font-weight:700}
.status{display:flex;align-items:center;gap:10px;padding:14px 16px;background:var(--card);border:1px solid var(--border);border-radius:var(--radius);margin-bottom:16px;font-size:.85em;font-weight:500}
.pulse{width:10px;height:10px;border-radius:50%;background:var(--green);animation:pulse 2s infinite;flex-shrink:0}
@keyframes pulse{0%,100%{box-shadow:0 0 0 0 var(--green)}50%{box-shadow:0 0 0 6px transparent}}
.status-time{margin-left:auto;font-size:.8em;color:var(--dim)}
.save-ind{display:flex;align-items:center;gap:6px;font-size:.75em;color:var(--dim);margin-bottom:12px;padding:0 4px;opacity:0;transition:opacity .3s}
.save-ind.show{opacity:1}
.save-ind .check{color:var(--green);font-weight:700}
.save-ind .err{color:var(--red);font-weight:700}
.btn{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;padding:16px;border:0;border-radius:var(--radius);font-size:1em;font-weight:700;cursor:pointer;transition:transform .1s}
.btn:active{transform:scale(.97)}
.btn:disabled{opacity:.5;pointer-events:none}
.btn-run{background:linear-gradient(135deg,var(--accent),var(--accent-light));color:#fff;box-shadow:0 4px 20px var(--accent)40}
.card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:18px;margin-bottom:14px}
.card-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}
.card-title{font-size:.75em;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:1.2px}
.card-sub{font-size:.7em;color:var(--dim)}
.days{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;margin-bottom:14px}
.day-btn{padding:11px 0;border-radius:10px;border:1px solid var(--border);background:var(--bg);color:var(--dim);font-size:.78em;font-weight:700;cursor:pointer;text-align:center;transition:all .2s;position:relative}
.day-btn.active{background:var(--accent);color:#fff;border-color:var(--accent);box-shadow:0 2px 12px var(--accent)50}
.day-btn .dot{position:absolute;top:4px;right:4px;width:6px;height:6px;border-radius:50%;background:var(--green);opacity:0}
.day-btn.has-slots .dot{opacity:1}
.quick{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin-bottom:14px}
.quick button{padding:10px 0;border-radius:10px;border:1px solid var(--border);background:var(--bg);color:var(--muted);font-size:.75em;font-weight:700;cursor:pointer;transition:all .2s}
.quick button:active{background:var(--accent);color:#fff;border-color:var(--accent)}
.hours{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}
.hour-cell{aspect-ratio:1;display:flex;align-items:center;justify-content:center;border-radius:10px;border:1px solid var(--border);background:var(--bg);font-size:.8em;font-weight:600;cursor:pointer;transition:all .15s;color:var(--dim)}
.hour-cell.on{background:var(--accent);color:#fff;border-color:var(--accent);box-shadow:0 2px 10px var(--accent)40}
.hour-cell:active{transform:scale(.9)}
.hist-item{display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--border);font-size:.85em}
.hist-item:last-child{border-bottom:0}
.hist-icon{width:32px;height:32px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:1em;flex-shrink:0}
.hist-icon.ok{background:var(--green-bg);color:var(--green)}
.hist-icon.err{background:var(--red-bg);color:var(--red)}
.hist-icon.run{background:var(--amber-bg);color:var(--amber)}
.hist-info{flex:1}
.hist-info .time{font-weight:600;font-size:.95em}
.hist-info .rel{font-size:.75em;color:var(--dim);margin-top:1px}
.hist-dur{font-size:.7em;color:var(--dim);font-weight:600;background:var(--bg);padding:3px 8px;border-radius:6px}
.sites-row{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}
.site-tag{font-size:.7em;padding:4px 8px;border-radius:6px;font-weight:600}
.site-tag.ok{background:var(--green-bg);color:var(--green)}
.site-tag.fail{background:var(--red-bg);color:var(--red)}
.empty{text-align:center;padding:30px 0;color:var(--dim);font-size:.9em}
.empty-icon{font-size:2em;margin-bottom:8px;opacity:.5}
.toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%) translateY(100px);background:var(--card);border:1px solid var(--border);padding:14px 24px;border-radius:var(--radius);font-size:.9em;font-weight:600;transition:transform .3s cubic-bezier(.4,0,.2,1);z-index:99;box-shadow:0 10px 40px rgba(0,0,0,.5);display:flex;align-items:center;gap:8px}
.toast.show{transform:translateX(-50%) translateY(0)}
.spinner{width:16px;height:16px;border:2px solid var(--border);border-top-color:var(--accent);border-radius:50%;animation:spin .6s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
</style>
</head><body>
<header><h1>MCrybar Vote</h1><span class="badge" id="badge">0x</span></header>
<div class="status"><div class="pulse"></div><span>Bot aktivni</span><span class="status-time" id="lastRun"></span></div>
<div class="save-ind" id="saveInd"><span id="saveIcon" class="check">&#10003;</span><span id="saveText"></span></div>
<button class="btn btn-run" onclick="run()" id="runBtn"><span id="runIcon">&#9654;</span> Spustit hlasovani</button>
<div class="card" style="margin-top:18px">
<div class="card-header"><span class="card-title">Tydenni plan</span><span class="card-sub" id="slotCount"></span></div>
<div class="days" id="days"></div>
<div class="quick">
<button onclick="quickSet(0)">Vyp</button>
<button onclick="quickSet(2)">2x</button>
<button onclick="quickSet(4)">4x</button>
<button onclick="quickSet(6)">6x</button>
<button onclick="quickSet(8)">8x</button>
</div>
<div class="hours" id="hours"></div>
<div style="margin-top:12px;font-size:.72em;color:var(--dim);text-align:center">UTC - Klikni na hodinu - Opakuje se kazdy tyden</div>
</div>
<div class="card">
<div class="card-header"><span class="card-title">Historie</span><span class="card-sub" id="histCount"></span></div>
<div id="hist"></div>
</div>
<div class="toast" id="toast"><span id="toastIcon"></span><span id="toastMsg"></span></div>
<script>
var D={mon:[],tue:[],wed:[],thu:[],fri:[],sat:[],sun:[]};
var CUR='mon';var saving=false;
var DK=['mon','tue','wed','thu','fri','sat','sun'];
var DN=['Po','Ut','St','Ct','Pa','So','Ne'];
function load(){
  fetch('/api/schedule').then(function(r){return r.json()}).then(function(d){
    D=d.days;updateAll();renderDays();renderHours();loadHist();
  });
}
function updateAll(){
  var t=0;for(var i=0;i<7;i++)t+=D[DK[i]].length;
  document.getElementById('badge').textContent=t+'x/tyd';
  document.getElementById('slotCount').textContent=t+' slotu/tyd';
}
function renderDays(){
  var el=document.getElementById('days');var h='';
  for(var i=0;i<7;i++){
    var k=DK[i];var has=D[k].length>0;
    h+='<div class="day-btn '+(k===CUR?'active':'')+(has?' has-slots':'')+'" onclick="setDay(\\''+k+'\\')">'+DN[i]+'<div class="dot"></div></div>';
  }
  el.innerHTML=h;
}
function setDay(k){CUR=k;renderDays();renderHours();}
function renderHours(){
  var el=document.getElementById('hours');el.innerHTML='';
  var slots=D[CUR];
  for(var h=0;h<24;h++){
    var d=document.createElement('div');
    d.className='hour-cell'+(slots.indexOf(h)>=0?' on':'');
    d.textContent=h;
    (function(hh){d.onclick=function(){toggleHour(hh);};})(h);
    el.appendChild(d);
  }
}
function toggleHour(h){
  if(saving)return;
  var arr=D[CUR];var idx=arr.indexOf(h);
  if(idx>=0)arr.splice(idx,1);else arr.push(h);
  arr.sort(function(a,b){return a-b;});
  doSave();
}
function quickSet(n){
  if(saving)return;
  var arr=D[CUR];arr.length=0;
  if(n>0){var step=Math.floor(24/n);for(var i=0;i<n;i++)arr.push(i*step);}
  doSave();
}
function doSave(){
  saving=true;
  fetch('/api/schedule',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({days:D})})
  .then(function(r){
    saving=false;
    if(!r.ok) return r.json().then(function(d){showError(d.err);});
    return r.json();
  }).then(function(d){
    if(d&&d.ok){renderDays();renderHours();updateAll();showSaved();}
  }).catch(function(e){
    saving=false;showError('Network: '+e);
  });
}
function showSaved(){
  var el=document.getElementById('saveInd');
  document.getElementById('saveIcon').className='check';
  document.getElementById('saveIcon').innerHTML='&#10003;';
  document.getElementById('saveText').textContent='Ulozeno '+new Date().toLocaleTimeString('cs-CZ',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  el.classList.add('show');
  setTimeout(function(){el.classList.remove('show');},3000);
}
function showError(msg){
  var el=document.getElementById('saveInd');
  document.getElementById('saveIcon').className='err';
  document.getElementById('saveIcon').innerHTML='&#10007;';
  document.getElementById('saveText').textContent=msg;
  el.classList.add('show');
  setTimeout(function(){el.classList.remove('show');},5000);
}
function loadHist(){
  fetch('/api/history').then(function(r){return r.json()}).then(function(h){
    var el=document.getElementById('hist');
    document.getElementById('histCount').textContent=h.length+' behu';
    if(!h.length){el.innerHTML='<div class="empty"><div class="empty-icon">&#128203;</div>Zatim zadne behy</div>';return;}
    var html='';
    for(var i=0;i<h.length;i++){
      var r=h[i];
      var icon=r.conclusion==='success'?'&#10003;':(r.status==='in_progress'?'&#9203;':'&#10005;');
      var cls=r.conclusion==='success'?'ok':(r.status==='in_progress'?'run':'err');
      var t=r.created_at.slice(5,16).replace('T',' ');
      var rel=relTime(r.created_at);
      var dur=r.updated_at?fmtDur(r.created_at,r.updated_at):'';
      html+='<div class="hist-item"><div class="hist-icon '+cls+'">'+icon+'</div><div class="hist-info"><div class="time">'+t+'</div><div class="rel">'+rel+'</div></div>'+(dur?'<div class="hist-dur">'+dur+'</div>':'')+'</div>';
    }
    el.innerHTML=html;
    document.getElementById('lastRun').textContent='Posledni: '+relTime(h[0].created_at);
    loadVoteHist();
  });
}
function loadVoteHist(){
  fetch('/api/vote-history').then(function(r){return r.json()}).then(function(vh){
    if(!vh||!vh.length)return;
    var el=document.getElementById('hist');
    for(var i=0;i<Math.min(vh.length,10);i++){
      var run=vh[i];
      var tags='';
      for(var j=0;j<run.results.length;j++){
        var s=run.results[j];
        var cls=s.status==='ok'?'ok':'fail';
        var icon=s.status==='ok'?'&#10003;':'&#10005;';
        tags+='<span class="site-tag '+cls+'">'+icon+' '+s.url+'</span>';
      }
      var row='<div class="sites-row" style="padding:4px 0 8px 44px">'+tags+'</div>';
      el.insertAdjacentHTML('beforeend',row);
    }
  });
}
function relTime(iso){
  var d=new Date(iso);var now=new Date();
  var s=Math.floor((now-d)/1000);
  if(s<60)return 'pred '+s+'s';
  var m=Math.floor(s/60);
  if(m<60)return 'pred '+m+' min';
  var h=Math.floor(m/60);
  if(h<24)return 'pred '+h+' h';
  var days=Math.floor(h/24);
  if(days<7)return 'pred '+days+' d';
  var w=Math.floor(days/7);
  if(w<5)return 'pred '+w+' tydny';
  return 'pred '+Math.floor(days/30)+' mes.';
}
function fmtDur(a,b){
  var ms=new Date(b)-new Date(a);
  var s=Math.floor(ms/1000);
  if(s<60)return s+'s';
  return Math.floor(s/60)+'m '+(s%60)+'s';
}
function run(){
  var btn=document.getElementById('runBtn');
  var icon=document.getElementById('runIcon');
  btn.disabled=true;icon.innerHTML='<div class="spinner"></div>';
  fetch('/api/run',{method:'POST'}).then(function(r){
    btn.disabled=false;icon.innerHTML='&#9654;';
    if(r.ok){showToast('&#128640;','Hlasovani se spousti...');setTimeout(loadHist,3000);}
    else{r.json().then(function(d){showToast('&#9888;&#65039;',d.err);});}
  });
}
function showToast(icon,msg){
  document.getElementById('toastIcon').innerHTML=icon;
  document.getElementById('toastMsg').textContent=msg;
  var t=document.getElementById('toast');
  t.classList.add('show');
  setTimeout(function(){t.classList.remove('show');},3000);
}
load();
</script>
</body></html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)   
