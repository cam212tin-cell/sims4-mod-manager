import os
import sys
import json
import shutil
import threading
import webbrowser
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

# ── Dossier Mods par défaut ───────────────────────────────────────────────────
DEFAULT_MODS = Path.home() / "Documents" / "Electronic Arts" / "The Sims 4" / "Mods"
MODS_DIR = DEFAULT_MODS if DEFAULT_MODS.exists() else Path.home()

EXTENSIONS = {".package", ".ts4script", ".disabled"}

# ── Lecture des mods ──────────────────────────────────────────────────────────
def scan_mods(folder: Path):
    mods = []
    for f in sorted(folder.rglob("*")):
        if f.suffix.lower() in EXTENSIONS and f.is_file():
            stat = f.stat()
            mods.append({
                "name": f.name,
                "path": str(f),
                "rel":  str(f.relative_to(folder)),
                "size": stat.st_size,
                "size_str": fmt_size(stat.st_size),
                "ext":  f.suffix.lower(),
                "enabled": f.suffix.lower() != ".disabled",
            })
    return mods

def fmt_size(b):
    if b < 1024: return f"{b} o"
    if b < 1_048_576: return f"{b/1024:.1f} Ko"
    return f"{b/1_048_576:.2f} Mo"

# ── HTML de l'interface ───────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sims 4 – Gestionnaire de mods</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:system-ui,sans-serif;background:#f5f4f0;color:#1a1a18;min-height:100vh}
  header{background:#fff;border-bottom:1px solid #e0ddd6;padding:14px 24px;display:flex;align-items:center;gap:12px;position:sticky;top:0;z-index:10}
  header h1{font-size:18px;font-weight:600;flex:1}
  .folder-bar{font-size:12px;color:#888;background:#f5f4f0;border:1px solid #ddd;border-radius:6px;padding:4px 10px;max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .stats{display:flex;gap:10px;flex-wrap:wrap;padding:16px 24px}
  .stat{background:#fff;border-radius:8px;border:1px solid #e8e6e0;padding:12px 18px;min-width:110px}
  .stat-val{font-size:22px;font-weight:600}
  .stat-label{font-size:12px;color:#888;margin-top:2px}
  .green{color:#1D9E75}.blue{color:#185FA5}.gray{color:#aaa}.red{color:#D85A30}
  .toolbar{display:flex;gap:8px;flex-wrap:wrap;padding:0 24px 14px;align-items:center}
  .toolbar input{padding:7px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;width:220px}
  .toolbar select{padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:14px;background:#fff;cursor:pointer}
  .toolbar button{padding:7px 14px;border:1px solid #ddd;border-radius:6px;font-size:13px;background:#fff;cursor:pointer}
  .toolbar button:hover{background:#f0ede6}
  .tag-bar{display:flex;gap:6px;flex-wrap:wrap;padding:0 24px 14px}
  .tag-btn{padding:3px 12px;border-radius:20px;font-size:12px;border:1px solid #ddd;background:#fff;cursor:pointer;transition:.15s}
  .tag-btn.active{background:#dbeafe;border-color:#93c5fd;color:#1e40af;font-weight:600}
  table{width:100%;border-collapse:collapse}
  thead th{background:#fff;border-bottom:1px solid #e0ddd6;padding:10px 14px;font-size:12px;color:#888;text-align:left;position:sticky;top:57px;z-index:5;cursor:pointer;user-select:none}
  thead th:hover{color:#333}
  tbody tr{background:#fff;border-bottom:1px solid #f0ede6;transition:.1s}
  tbody tr:hover{background:#faf9f6}
  td{padding:9px 14px;font-size:13px;vertical-align:middle}
  .name-cell{font-weight:500;max-width:300px;word-break:break-all}
  .badge{font-size:11px;padding:2px 8px;border-radius:10px;font-weight:500;display:inline-block}
  .badge-pkg{background:#E1F5EE;color:#085041}
  .badge-sc{background:#E6F1FB;color:#0C447C}
  .badge-off{background:#f0ede6;color:#888}
  .tag{font-size:11px;padding:2px 8px;border-radius:10px;font-weight:500;margin:2px;display:inline-block}
  .tag-Vêtements{background:#EEEDFE;color:#3C3489}
  .tag-Cheveux{background:#E1F5EE;color:#085041}
  .tag-Maquillage{background:#FBEAF0;color:#72243E}
  .tag-Décoration{background:#FAEEDA;color:#633806}
  .tag-Gameplay{background:#E6F1FB;color:#0C447C}
  .tag-Corps{background:#FAECE7;color:#993C1D}
  .tag-Accessoires{background:#EAF3DE;color:#27500A}
  .tag-Script{background:#f0ede6;color:#555}
  .tag-Autre{background:#f5f4f0;color:#888}
  .action-btn{padding:4px 10px;border-radius:5px;border:1px solid #ddd;font-size:12px;cursor:pointer;background:#fff;margin-right:4px;transition:.1s}
  .action-btn:hover{background:#fdf2f2;border-color:#fca5a5;color:#dc2626}
  .del-btn{border-color:#fca5a5;color:#dc2626}
  .del-btn:hover{background:#dc2626;color:#fff}
  .toggle-btn:hover{background:#f0fdf4;border-color:#86efac;color:#166534}
  .sel-bar{display:none;background:#1D9E75;color:#fff;padding:10px 24px;font-size:13px;align-items:center;gap:12px}
  .sel-bar.show{display:flex}
  .sel-bar button{padding:5px 14px;border-radius:5px;border:none;font-size:13px;cursor:pointer;font-weight:500}
  .del-all{background:#dc2626;color:#fff}
  .del-all:hover{background:#b91c1c}
  .cancel-sel{background:rgba(255,255,255,.2);color:#fff}
  .cancel-sel:hover{background:rgba(255,255,255,.35)}
  .empty{text-align:center;padding:4rem;color:#aaa;font-size:15px}
  .wrap{padding:0 24px 40px}
  .confirm-overlay{position:fixed;inset:0;background:rgba(0,0,0,.4);display:flex;align-items:center;justify-content:center;z-index:100}
  .confirm-box{background:#fff;border-radius:12px;padding:28px 32px;max-width:400px;width:90%;box-shadow:0 8px 32px rgba(0,0,0,.18)}
  .confirm-box h2{font-size:18px;font-weight:600;margin-bottom:8px}
  .confirm-box p{font-size:14px;color:#555;margin-bottom:20px;line-height:1.5}
  .confirm-actions{display:flex;gap:10px;justify-content:flex-end}
  .btn-cancel{padding:8px 18px;border:1px solid #ddd;border-radius:6px;background:#fff;cursor:pointer;font-size:14px}
  .btn-delete{padding:8px 18px;border:none;border-radius:6px;background:#dc2626;color:#fff;cursor:pointer;font-size:14px;font-weight:500}
  .btn-delete:hover{background:#b91c1c}
  .toast{position:fixed;bottom:24px;right:24px;background:#1a1a18;color:#fff;padding:12px 20px;border-radius:8px;font-size:14px;z-index:200;opacity:0;transition:opacity .3s;pointer-events:none}
  .toast.show{opacity:1}
  .subdir{font-size:11px;color:#aaa;display:block;font-weight:400}
</style>
</head>
<body>

<header>
  <h1>🎮 Sims 4 – Gestionnaire de mods</h1>
  <div class="folder-bar" id="folder-path" title="">Chargement…</div>
  <button onclick="reload()" style="padding:6px 12px;border:1px solid #ddd;border-radius:6px;background:#fff;cursor:pointer;font-size:13px">↻ Actualiser</button>
</header>

<div class="sel-bar" id="sel-bar">
  <span id="sel-count">0 sélectionnés</span>
  <button class="del-all" onclick="deleteSelected()">🗑 Supprimer la sélection</button>
  <button class="cancel-sel" onclick="clearSel()">Annuler</button>
</div>

<div class="stats" id="stats"></div>

<div class="toolbar">
  <input type="text" id="search" placeholder="🔍 Rechercher un mod…" oninput="render()">
  <select id="type-sel" onchange="render()">
    <option value="all">Tous les types</option>
    <option value=".package">.package</option>
    <option value=".ts4script">.ts4script</option>
    <option value=".disabled">Désactivés</option>
  </select>
  <select id="size-sel" onchange="render()">
    <option value="all">Toutes les tailles</option>
    <option value="small">Petits (&lt; 1 Mo)</option>
    <option value="medium">Moyens (1–10 Mo)</option>
    <option value="big">Grands (&gt; 10 Mo)</option>
  </select>
  <button onclick="exportCSV()">⬇ Exporter CSV</button>
  <button onclick="toggleSelMode()" id="sel-mode-btn">☑ Sélection multiple</button>
</div>

<div class="tag-bar" id="tag-bar"></div>

<div class="wrap">
  <table>
    <thead>
      <tr>
        <th id="th-check" style="width:36px;display:none"><input type="checkbox" id="check-all" onchange="toggleAll(this.checked)"></th>
        <th onclick="sortBy('name')">Nom ↕</th>
        <th onclick="sortBy('ext')">Type ↕</th>
        <th>Catégorie</th>
        <th onclick="sortBy('size')">Taille ↕</th>
        <th>Actions</th>
      </tr>
    </thead>
    <tbody id="tbody"></tbody>
  </table>
  <div class="empty" id="empty" style="display:none">Aucun mod trouvé.</div>
</div>

<div class="confirm-overlay" id="confirm" style="display:none">
  <div class="confirm-box">
    <h2>⚠️ Confirmer la suppression</h2>
    <p id="confirm-msg"></p>
    <div class="confirm-actions">
      <button class="btn-cancel" onclick="closeConfirm()">Annuler</button>
      <button class="btn-delete" id="confirm-ok">Supprimer définitivement</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const TAGS_ALL=['Vêtements','Cheveux','Maquillage','Décoration','Gameplay','Corps','Accessoires','Script','Autre'];
let mods=[], activeTag=null, sortCol='name', sortDir=1, selMode=false, selected=new Set();

function guessTag(name){
  const n=name.toLowerCase();
  if(/hair|braid|curl|loc|wave|chev/.test(n))return['Cheveux'];
  if(/skin|body|corps|muscle|fat|overlay/.test(n))return['Corps'];
  if(/dress|skirt|pants|shirt|jeans|top|blouse|robe|outfit|cloth|coat|jacket|vêt/.test(n))return['Vêtements'];
  if(/makeup|blush|lipstick|eyeshadow|eyeliner|maquill|foundation|contour/.test(n))return['Maquillage'];
  if(/ring|earring|necklace|bracelet|hat|glasses|acc/.test(n))return['Accessoires'];
  if(/sofa|chair|table|lamp|carpet|wall|floor|furniture|kitchen|bed|door|window|décor/.test(n))return['Décoration'];
  if(/mod|command|mccc|slice|gameplay|cheat|whim/.test(n))return['Gameplay'];
  if(/script|\.ts4script/.test(n))return['Script'];
  return['Autre'];
}

async function load(){
  const r=await fetch('/api/mods');
  const data=await r.json();
  mods=data.mods.map(m=>({...m,tags:guessTag(m.name)}));
  document.getElementById('folder-path').textContent=data.folder;
  document.getElementById('folder-path').title=data.folder;
  render();
}

function stats(){
  const pkg=mods.filter(m=>m.ext==='.package').length;
  const sc=mods.filter(m=>m.ext==='.ts4script').length;
  const dis=mods.filter(m=>m.ext==='.disabled').length;
  const total=mods.reduce((a,m)=>a+m.size,0);
  document.getElementById('stats').innerHTML=`
    <div class="stat"><div class="stat-val">${mods.length}</div><div class="stat-label">Total</div></div>
    <div class="stat"><div class="stat-val green">${pkg}</div><div class="stat-label">.package</div></div>
    <div class="stat"><div class="stat-val blue">${sc}</div><div class="stat-label">Scripts</div></div>
    <div class="stat"><div class="stat-val gray">${dis}</div><div class="stat-label">Désactivés</div></div>
    <div class="stat"><div class="stat-val">${fmtSize(total)}</div><div class="stat-label">Taille totale</div></div>`;
}

function fmtSize(b){
  if(b<1024)return b+' o';
  if(b<1048576)return(b/1024).toFixed(1)+' Ko';
  return(b/1048576).toFixed(2)+' Mo';
}

function tagBar(){
  const used=[...new Set(mods.flatMap(m=>m.tags))].sort();
  document.getElementById('tag-bar').innerHTML=used.map(t=>`
    <button class="tag-btn${activeTag===t?' active':''}" onclick="toggleTag('${t}')">${t}</button>`).join('');
}

function toggleTag(t){activeTag=activeTag===t?null:t;render();}

function sortBy(col){
  if(sortCol===col)sortDir*=-1;else{sortCol=col;sortDir=1;}
  render();
}

function render(){
  stats();tagBar();
  const q=document.getElementById('search').value.toLowerCase();
  const tf=document.getElementById('type-sel').value;
  const sf=document.getElementById('size-sel').value;
  let list=mods.filter(m=>{
    if(q&&!m.name.toLowerCase().includes(q))return false;
    if(tf!=='all'&&m.ext!==tf)return false;
    if(activeTag&&!m.tags.includes(activeTag))return false;
    if(sf==='small'&&m.size>=1048576)return false;
    if(sf==='medium'&&(m.size<1048576||m.size>=10485760))return false;
    if(sf==='big'&&m.size<10485760)return false;
    return true;
  });
  list.sort((a,b)=>{
    let va=a[sortCol],vb=b[sortCol];
    if(typeof va==='string')return va.localeCompare(vb)*sortDir;
    return(va-vb)*sortDir;
  });
  const tbody=document.getElementById('tbody');
  const empty=document.getElementById('empty');
  if(!list.length){tbody.innerHTML='';empty.style.display='block';return;}
  empty.style.display='none';
  const thCheck=document.getElementById('th-check');
  thCheck.style.display=selMode?'table-cell':'none';
  tbody.innerHTML=list.map(m=>{
    const badge=m.ext==='.package'?'badge-pkg':m.ext==='.ts4script'?'badge-sc':'badge-off';
    const label=m.ext==='.package'?'.package':m.ext==='.ts4script'?'.ts4script':'.disabled';
    const tags=m.tags.map(t=>`<span class="tag tag-${t}">${t}</span>`).join('');
    const sub=m.rel.includes('/')||m.rel.includes('\\')?`<span class="subdir">${m.rel.replace(m.name,'')}</span>`:'';
    const chk=selMode?`<td><input type="checkbox" ${selected.has(m.path)?'checked':''} onchange="toggleSel('${m.path.replace(/\\/g,'\\\\').replace(/'/g,"\\'")}',this.checked)"></td>`:'';
    const toggleLbl=m.enabled?'Désactiver':'Activer';
    return`<tr>
      ${chk}
      <td class="name-cell">${m.name}${sub}</td>
      <td><span class="badge ${badge}">${label}</span></td>
      <td>${tags}</td>
      <td>${m.size_str}</td>
      <td>
        <button class="action-btn toggle-btn" onclick="toggleMod('${m.path.replace(/\\/g,'\\\\').replace(/'/g,"\\'")}')">${toggleLbl}</button>
        <button class="action-btn del-btn" onclick="askDelete('${m.path.replace(/\\/g,'\\\\').replace(/'/g,"\\'")}','${m.name.replace(/'/g,"\\'")}')">🗑 Supprimer</button>
      </td>
    </tr>`;
  }).join('');
}

// ── Supprimer un mod ──────────────────────────────────────────────────────────
let pendingAction=null;
function askDelete(path,name){
  document.getElementById('confirm-msg').textContent=`Supprimer définitivement "${name}" ? Cette action est irréversible.`;
  document.getElementById('confirm-ok').onclick=()=>doDelete([path]);
  document.getElementById('confirm').style.display='flex';
}
function deleteSelected(){
  const paths=[...selected];
  document.getElementById('confirm-msg').textContent=`Supprimer définitivement ${paths.length} mod(s) ? Cette action est irréversible.`;
  document.getElementById('confirm-ok').onclick=()=>doDelete(paths);
  document.getElementById('confirm').style.display='flex';
}
async function doDelete(paths){
  closeConfirm();
  const r=await fetch('/api/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({paths})});
  const d=await r.json();
  showToast(d.message);
  selected.clear();
  updateSelBar();
  await load();
}
function closeConfirm(){document.getElementById('confirm').style.display='none';}

// ── Activer / désactiver ──────────────────────────────────────────────────────
async function toggleMod(path){
  const r=await fetch('/api/toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path})});
  const d=await r.json();
  showToast(d.message);
  await load();
}

// ── Sélection multiple ────────────────────────────────────────────────────────
function toggleSelMode(){
  selMode=!selMode;
  selected.clear();
  document.getElementById('sel-mode-btn').textContent=selMode?'✕ Quitter la sélection':'☑ Sélection multiple';
  updateSelBar();render();
}
function toggleSel(path,checked){
  if(checked)selected.add(path);else selected.delete(path);
  updateSelBar();
}
function toggleAll(checked){
  document.querySelectorAll('tbody input[type=checkbox]').forEach(cb=>{
    cb.checked=checked;
    const path=cb.closest('tr').querySelector('.action-btn.del-btn').getAttribute('onclick').match(/'([^']+)'/)[1].replace(/\\'/g,"'").replace(/\\\\/g,'\\');
    if(checked)selected.add(path);else selected.delete(path);
  });
  updateSelBar();
}
function clearSel(){selected.clear();document.getElementById('check-all').checked=false;updateSelBar();render();}
function updateSelBar(){
  const bar=document.getElementById('sel-bar');
  if(selMode&&selected.size>0){bar.classList.add('show');document.getElementById('sel-count').textContent=`${selected.size} mod(s) sélectionné(s)`;}
  else bar.classList.remove('show');
}

// ── Export CSV ────────────────────────────────────────────────────────────────
function exportCSV(){
  const rows=[['Nom','Type','Taille','Catégories','Chemin']];
  mods.forEach(m=>rows.push([m.name,m.ext,m.size_str,m.tags.join('|'),m.path]));
  const csv=rows.map(r=>r.map(v=>`"${String(v).replace(/"/g,'""')}"`).join(',')).join('\n');
  const a=document.createElement('a');
  a.href='data:text/csv;charset=utf-8,\uFEFF'+encodeURIComponent(csv);
  a.download='sims4_mods.csv';a.click();
}

function reload(){load();}

function showToast(msg){
  const t=document.getElementById('toast');
  t.textContent=msg;t.classList.add('show');
  setTimeout(()=>t.classList.remove('show'),3000);
}

load();
</script>
</body>
</html>"""

# ── Serveur HTTP ──────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass  # silence les logs

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/" or p == "/index.html":
            self._send(200, "text/html", HTML.encode())
        elif p == "/api/mods":
            data = {"folder": str(MODS_DIR), "mods": scan_mods(MODS_DIR)}
            self._send(200, "application/json", json.dumps(data).encode())
        else:
            self._send(404, "text/plain", b"Not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        p = urlparse(self.path).path

        if p == "/api/delete":
            deleted, errors = [], []
            for path in body.get("paths", []):
                try:
                    os.remove(path)
                    deleted.append(os.path.basename(path))
                except Exception as e:
                    errors.append(str(e))
            msg = f"{len(deleted)} mod(s) supprimé(s)." + (f" Erreurs : {'; '.join(errors)}" if errors else "")
            self._send(200, "application/json", json.dumps({"message": msg}).encode())

        elif p == "/api/toggle":
            path = Path(body.get("path", ""))
            try:
                if path.suffix.lower() == ".disabled":
                    # Réactiver : retirer .disabled
                    new_path = path.with_suffix("")
                    path.rename(new_path)
                    msg = f"{new_path.name} activé."
                else:
                    # Désactiver : ajouter .disabled
                    new_path = Path(str(path) + ".disabled")
                    path.rename(new_path)
                    msg = f"{new_path.name} désactivé."
                self._send(200, "application/json", json.dumps({"message": msg}).encode())
            except Exception as e:
                self._send(500, "application/json", json.dumps({"message": str(e)}).encode())
        else:
            self._send(404, "text/plain", b"Not found")

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

# ── Lancement ─────────────────────────────────────────────────────────────────
def main():
    port = 8765
    server = HTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"✅ Application lancée → {url}")
    print(f"📁 Dossier Mods : {MODS_DIR}")
    print("   Ferme cette fenêtre pour quitter.")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
