"""
hand_web.py — Interface navigateur pour piloter les mains Inspire et enregistrer leurs états.

Lancement sur le robot (aucune session graphique nécessaire, marche en SSH) :
    python3 hand_web.py                 # les deux mains, port 8090
    python3 hand_web.py --hand r        # main droite seule
    python3 hand_web.py --port 8091

Puis, depuis n'importe quel appareil du réseau :
    http://192.168.123.164:8090

Fonctionne sous python3 et python3.8 : stdlib uniquement (http.server), aucune dépendance
web à installer, et toute l'I/O Modbus passe par hand_worker.HandWorker.

ARCHITECTURE
    Un thread HandWorker par main détient la connexion Modbus (cf. hand_worker.py).
    Le serveur HTTP est multi-thread : chaque requête lit l'état via snapshot() ou pousse
    un ordre via send(), sans jamais toucher au Modbus. La page interroge /api/state en
    boucle et n'a donc aucun état propre — recharger la page ne perturbe rien.

SÉCURITÉ
    Écoute par défaut sur 0.0.0.0 : toute machine du réseau 192.168.123.x peut piloter
    les mains. Pas d'authentification. C'est voulu pour un réseau robot isolé ; utiliser
    --bind 127.0.0.1 si le robot est sur un réseau partagé.
"""

import os
import sys
import json
import argparse
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import hand_control as hc
from hand_worker import demarrer_workers, PRESETS, SIDE_LABEL, POS_MIN, POS_MAX, POLL_HZ

WORKERS = {}            # side -> HandWorker
POSES = {}              # side -> {nom: [6 positions]}
DERNIER_LOG = {}        # side -> frames, rempli à l'arrêt de l'enregistrement
GESTES = {}             # nom -> {side: [6 positions]}, capture instantanée des deux mains
_LOCK = threading.Lock()

# Identifiant du buffer d'enregistrement courant, et celui déjà écrit sur disque.
# Sans ça, cliquer « Enregistrer » deux fois sans refaire un cycle démarrer→arrêter
# réécrivait silencieusement le MÊME enregistrement sous un nouveau nom (bug qui a
# produit 13 fichiers identiques le 2026-08-05).
_LOG_ID = 0
_LOG_ID_SAUVE = None

FICHIER_GESTES = hc.FICHIER_GESTES      # chemin absolu, à côté de hand_control.py


def amplitude(frames):
    """Amplitude de mouvement par doigt : sert à détecter un enregistrement figé."""
    if not frames:
        return []
    pos = [f["position"] for f in frames]
    return [max(p[i] for p in pos) - min(p[i] for p in pos) for i in range(6)]


def _arreter_enregistrement():
    """Arrête l'enregistrement sur toutes les mains et publie le buffer sous un nouvel id."""
    global _LOG_ID
    with _LOCK:
        DERNIER_LOG.clear()
        for side, w in WORKERS.items():
            DERNIER_LOG[side] = w.stop_recording()
        _LOG_ID += 1
        n = max((len(v) for v in DERNIER_LOG.values()), default=0)
        amp = {s: amplitude(f) for s, f in DERNIER_LOG.items()}
    return {"recording": False, "n": n, "amplitude": amp}


def sauver_gestes():
    """Écrit GESTES sur disque immédiatement — un geste capturé n'est jamais en attente."""
    chemin = os.path.abspath(FICHIER_GESTES)
    hc.sauvegarder(chemin, {
        "date": datetime.now().isoformat(timespec="seconds"),
        "finger_order": hc.FINGER_NAMES,
        "position_range": "0-2000, 0=ouvert 2000=fermé",
        "hand_ip_mapping": dict(hc.HAND_IPS),
        "hand_ip_mapping_verified": True,
        "gestes": GESTES,
    })
    return chemin


# ── Page ────────────────────────────────────────────────────────────────────
# Auto-porteuse : pas de CDN, le robot n'a pas forcément internet.
PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mains Inspire</title>
<style>
 :root{color-scheme:dark}
 body{margin:0;background:#14161a;color:#e6e6e6;
      font:14px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
 header{padding:10px 16px;background:#1d2027;border-bottom:1px solid #2c313a;
        display:flex;align-items:center;gap:16px;flex-wrap:wrap;position:sticky;top:0;z-index:5}
 h1{font-size:16px;margin:0;font-weight:600}
 .hands{display:flex;flex-wrap:wrap;gap:16px;padding:16px}
 .hand{flex:1 1 420px;background:#1d2027;border:1px solid #2c313a;border-radius:10px;padding:14px}
 .hand h2{font-size:14px;margin:0 0 2px}
 .ip{color:#8b93a1;font-size:12px;margin-bottom:12px}
 .row{display:grid;grid-template-columns:88px 1fr 132px;align-items:center;gap:10px;margin:7px 0}
 .row label{text-align:right;color:#b8c0cc;font-size:13px}
 input[type=range]{width:100%;accent-color:#4a9eff}
 .val{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;color:#8b93a1;white-space:nowrap}
 button{background:#2a2f38;color:#e6e6e6;border:1px solid #3a414d;border-radius:6px;
        padding:6px 11px;cursor:pointer;font-size:13px}
 button:hover{background:#333945}
 button.on{background:#1c6b3a;border-color:#2a8a4e}
 button.rec{background:#8b2020;border-color:#a33}
 select,input[type=text]{background:#2a2f38;color:#e6e6e6;border:1px solid #3a414d;
        border-radius:6px;padding:5px 8px;font-size:13px}
 .bar{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin-top:12px}
 .etat{font-size:12px;color:#8b93a1;margin-top:9px;min-height:16px}
 .souple{color:#5ac37d}.err{color:#ff6b6b}
 .rec-info{font-family:ui-monospace,monospace;color:#8b93a1;font-size:12px}
 button.geste{background:#1c4f8b;border-color:#2a6fbf;font-weight:600}
 button.geste:hover{background:#245fa6}
 .lien{color:#8b93a1;font-size:12px;cursor:pointer}
 .gestes{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px}
 .chip{background:#232833;border:1px solid #333a47;border-radius:14px;
       padding:3px 6px 3px 11px;font-size:12px;display:flex;align-items:center;gap:5px}
 .chip b{font-weight:600}
 .chip button{padding:1px 6px;font-size:11px;border-radius:10px;line-height:1.5}
</style></head><body>
<header>
  <h1>Mains Inspire</h1>
  <input type="text" id="gnom" placeholder="nom du geste" size="14"
         onkeydown="if(event.key==='Enter')capturerGeste()">
  <button id="btnGeste" class="geste" onclick="capturerGeste()">📸 Capturer le geste</button>
  <span id="gInfo" class="rec-info"></span>
  <span style="flex:1"></span>
  <details><summary class="lien">enregistrement continu…</summary>
    <div class="bar">
      <button id="btnRec" onclick="toggleRec()">⏺ Démarrer</button>
      <span id="recInfo" class="rec-info">à l'arrêt</span>
      <input type="text" id="fname" value="log_mains.pkl" size="16">
      <button onclick="save()">💾 Enregistrer</button>
    </div>
  </details>
</header>
<div id="gestes" class="gestes"></div>
<div class="hands" id="hands"></div>
<script>
const FINGERS=__FINGERS__, SIDES=__SIDES__, LABELS=__LABELS__, IPS=__IPS__,
      PRESETS=__PRESETS__, GESTES_INIT=__GESTES__;
let teach={}, dragging=null, recording=false;

// Construction de la page : une carte par main.
document.getElementById('hands').innerHTML = SIDES.map(s=>`
 <div class="hand">
  <h2>Main ${LABELS[s]}</h2><div class="ip">${IPS[s]}</div>
  ${FINGERS.map((f,i)=>`<div class="row">
     <label>${f}</label>
     <input type="range" min="${__PMIN__}" max="${__PMAX__}" step="10" value="0"
            id="sl-${s}-${i}"
            oninput="onSlide('${s}')" onpointerdown="dragging='${s}'"
            onpointerup="dragging=null" onpointercancel="dragging=null">
     <span class="val" id="rd-${s}-${i}">—</span></div>`).join('')}
  <div class="bar">
    <button id="tc-${s}" onclick="toggleTeach('${s}')">Mode SOUPLE</button>
    <select id="ps-${s}" onchange="preset('${s}')">
      <option value="">Preset…</option>
      ${Object.keys(PRESETS).map(p=>`<option>${p}</option>`).join('')}
    </select>
    <button onclick="cmd('${s}','clear_errors')">Erreurs ↺</button>
  </div>
  <div class="bar">
    <input type="text" id="pn-${s}" placeholder="nom de pose" size="10">
    <button onclick="capture('${s}')">Capturer</button>
    <select id="pl-${s}"><option value="">poses…</option></select>
    <button onclick="replay('${s}')">Rejouer</button>
  </div>
  <div class="etat" id="st-${s}">connexion…</div>
 </div>`).join('');

async function post(url,body){
  return fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify(body)}).then(r=>r.json());
}
function positions(s){return FINGERS.map((_,i)=>+document.getElementById(`sl-${s}-${i}`).value);}

function onSlide(s){ post('/api/cmd',{side:s,kind:'positions',value:positions(s)}); }

async function toggleTeach(s){
  teach[s]=!teach[s];
  await post('/api/cmd',{side:s,kind:'teach',value:teach[s]});
  const b=document.getElementById('tc-'+s);
  b.classList.toggle('on',teach[s]);
  FINGERS.forEach((_,i)=>document.getElementById(`sl-${s}-${i}`).disabled=teach[s]);
}
async function preset(s){
  const sel=document.getElementById('ps-'+s), p=sel.value; sel.value='';
  if(!p) return;
  if(teach[s]) await toggleTeach(s);          // sinon la boucle de suivi l'écrase
  PRESETS[p].forEach((v,i)=>document.getElementById(`sl-${s}-${i}`).value=v);
  post('/api/cmd',{side:s,kind:'positions',value:PRESETS[p]});
}
function cmd(s,k,v){ post('/api/cmd',{side:s,kind:k,value:v}); }

async function capture(s){
  const inp=document.getElementById('pn-'+s);
  const r=await post('/api/pose',{side:s,action:'capture',nom:inp.value.trim()});
  inp.value=''; majPoses(s,r.poses);
}
async function replay(s){
  const nom=document.getElementById('pl-'+s).value; if(!nom) return;
  if(teach[s]) await toggleTeach(s);
  const r=await post('/api/pose',{side:s,action:'replay',nom:nom});
  if(r.positions) r.positions.forEach((v,i)=>document.getElementById(`sl-${s}-${i}`).value=v);
}
function majPoses(s,noms){
  const sel=document.getElementById('pl-'+s), cur=sel.value;
  sel.innerHTML='<option value="">poses…</option>'+noms.map(n=>`<option>${n}</option>`).join('');
  if(noms.includes(cur)) sel.value=cur;
}

// — Gestes : un clic capture la position courante des DEUX mains et l'écrit sur
//   disque immédiatement. Pas de cycle démarrer/arrêter, donc rien à oublier.
async function capturerGeste(){
  const inp=document.getElementById('gnom'), nom=inp.value.trim();
  const info=document.getElementById('gInfo');
  if(!nom){ info.textContent='⚠ donne un nom'; info.className='rec-info err'; return; }
  const r=await post('/api/geste',{action:'capture',nom:nom});
  if(!r.ok){ info.textContent='⚠ '+r.error; info.className='rec-info err'; return; }
  inp.value='';
  info.textContent=(r.ecrase?'↻ remplacé : ':'✓ capturé : ')+r.nom;
  info.className='rec-info souple';
  majGestes(r.gestes);
}
async function rejouerGeste(nom){ await post('/api/geste',{action:'rejouer',nom:nom}); }
async function supprGeste(nom){
  if(!confirm('Supprimer le geste "'+nom+'" ?')) return;
  const r=await post('/api/geste',{action:'supprimer',nom:nom}); majGestes(r.gestes);
}
function majGestes(noms){
  document.getElementById('gestes').innerHTML = (noms||[]).map(n=>
    `<span class="chip"><b>${n}</b>
      <button onclick="rejouerGeste('${n}')" title="rejouer">▶</button>
      <button onclick="supprGeste('${n}')" title="supprimer">✕</button></span>`).join('');
}

async function toggleRec(){
  const r=await post('/api/record',{action:recording?'stop':'start'});
  recording=r.recording;
  const b=document.getElementById('btnRec');
  b.textContent=recording?'⏹ Arrêter':'⏺ Démarrer';
  b.classList.toggle('rec',recording);
  if(!recording) document.getElementById('recInfo').textContent=
      `arrêté — ${r.n} frames en mémoire`;
}
async function save(){
  const r=await post('/api/save',{filename:document.getElementById('fname').value});
  if(!r.ok){ alert('Erreur : '+r.error); return; }
  // Un enregistrement figé veut presque toujours dire que la main n'a pas bougé
  // pendant la prise : on prévient au lieu de laisser croire que c'est bon.
  alert(`Écrit : ${r.path} (${r.n} frames)` +
        (r.fige?'\n\n⚠ ATTENTION : la main n\'a pas bougé pendant cet enregistrement '
               +'(amplitude quasi nulle). Le fichier ne contient qu\'une pose figée.':''));
}

// Boucle d'affichage : la page ne garde aucun état, tout vient du serveur.
async function poll(){
  try{
    const st=await fetch('/api/state').then(r=>r.json());
    recording=st.recording;
    if(recording) document.getElementById('recInfo').textContent=`⏺ ${st.n_frames} frames`;
    for(const s of SIDES){
      const h=st.hands[s]; if(!h) continue;
      const el=document.getElementById('st-'+s);
      if(h.error){ el.textContent='⚠ '+h.error; el.className='etat err'; continue; }
      if(!h.state) continue;
      const {position:p,angle:a,force:f}=h.state;
      FINGERS.forEach((_,i)=>{
        document.getElementById(`rd-${s}-${i}`).textContent=
          `pos ${String(p[i]).padStart(4)} ang ${String(a[i]).padStart(4)} ${String(f[i]).padStart(5)}g`;
        // En mode souple les curseurs suivent la main ; sinon on ne touche pas
        // à celui que l'utilisateur est en train de faire glisser.
        if(teach[s] && dragging!==s) document.getElementById(`sl-${s}-${i}`).value=p[i];
      });
      el.textContent=teach[s]?'souple — bouge les doigts à la main':'rigide';
      el.className=teach[s]?'etat souple':'etat';
    }
  }catch(e){}
  setTimeout(poll,150);
}
// Aligne les curseurs sur la position réelle au chargement, pour ne pas
// envoyer une consigne de 0 au premier mouvement.
majGestes(GESTES_INIT);
fetch('/api/state').then(r=>r.json()).then(st=>{
  for(const s of SIDES){
    const h=st.hands[s];
    if(h&&h.state) h.state.position.forEach((v,i)=>document.getElementById(`sl-${s}-${i}`).value=v);
  }
  poll();
});
</script></body></html>"""


def page_html():
    remp = {
        "__FINGERS__": json.dumps(hc.FINGER_NAMES),
        "__SIDES__": json.dumps(list(WORKERS)),
        "__LABELS__": json.dumps(SIDE_LABEL),
        "__IPS__": json.dumps({s: w.hand.ip for s, w in WORKERS.items()}),
        "__PRESETS__": json.dumps(PRESETS),
        "__GESTES__": json.dumps(sorted(GESTES)),
        "__PMIN__": str(POS_MIN),
        "__PMAX__": str(POS_MAX),
    }
    html = PAGE
    for k, v in remp.items():
        html = html.replace(k, v)
    return html


# ── Serveur ─────────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass          # une ligne par requête à 7 Hz noierait la console

    def _send(self, code, body, ctype):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj), "application/json; charset=utf-8")

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or "{}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, page_html(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            hands = {}
            for side, w in WORKERS.items():
                state, err = w.snapshot()
                hands[side] = {"state": state, "error": err, "teach": w.teach}
            rec = any(w.is_recording() for w in WORKERS.values())
            n = max((w.n_frames() for w in WORKERS.values()), default=0)
            self._json({"hands": hands, "recording": rec, "n_frames": n})
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        try:
            b = self._body()
        except Exception as e:
            return self._json({"error": f"corps illisible: {e}"}, 400)

        if self.path == "/api/cmd":
            w = WORKERS.get(b.get("side"))
            if not w:
                return self._json({"error": "main inconnue"}, 400)
            kind = b.get("kind")
            if kind not in ("positions", "teach", "clear_errors"):
                return self._json({"error": f"ordre inconnu: {kind}"}, 400)
            val = b.get("value")
            if kind == "positions":
                if not (isinstance(val, list) and len(val) == 6):
                    return self._json({"error": "positions: 6 valeurs attendues"}, 400)
                val = [max(POS_MIN, min(POS_MAX, int(v))) for v in val]
            w.send(kind, val)
            return self._json({"ok": True})

        if self.path == "/api/pose":
            side = b.get("side")
            w = WORKERS.get(side)
            if not w:
                return self._json({"error": "main inconnue"}, 400)
            with _LOCK:
                poses = POSES.setdefault(side, {})
                if b.get("action") == "capture":
                    state, _ = w.snapshot()
                    if not state:
                        return self._json({"error": "pas d'état"}, 400)
                    nom = (b.get("nom") or "").strip() or f"pose{len(poses) + 1}"
                    poses[nom] = list(state["position"])
                    return self._json({"ok": True, "poses": list(poses)})
                nom = b.get("nom")
                if nom not in poses:
                    return self._json({"error": "pose inconnue"}, 400)
                w.send("positions", poses[nom])
                return self._json({"ok": True, "positions": poses[nom], "poses": list(poses)})

        if self.path == "/api/geste":
            action = b.get("action")
            with _LOCK:
                if action == "capture":
                    nom = (b.get("nom") or "").strip()
                    if not nom:
                        return self._json({"ok": False, "error": "donne un nom au geste"})
                    g = {}
                    for side, w in WORKERS.items():
                        state, err = w.snapshot()
                        if not state:
                            return self._json({"ok": False,
                                               "error": f"main {side} sans état ({err})"})
                        pos = list(state["position"])
                        # Un POS_ACT non initialisé (main redémarrée, DOF jamais commandé)
                        # serait figé dans le geste puis renvoyé en consigne plus tard.
                        hors = hc.positions_hors_plage(pos)
                        if hors:
                            noms = ", ".join(f"{hc.FINGER_NAMES[i]}={pos[i]}" for i in hors)
                            return self._json({"ok": False, "error":
                                f"main {side} : lecture aberrante ({noms}). Bouge ce doigt "
                                f"une fois (curseur) pour réinitialiser le capteur, puis "
                                f"recapture."})
                        g[side] = pos
                    ecrase = nom in GESTES
                    GESTES[nom] = g
                    chemin = sauver_gestes()
                    return self._json({"ok": True, "nom": nom, "positions": g,
                                       "ecrase": ecrase, "path": chemin,
                                       "gestes": sorted(GESTES)})
                if action == "supprimer":
                    GESTES.pop(b.get("nom"), None)
                    sauver_gestes()
                    return self._json({"ok": True, "gestes": sorted(GESTES)})
                if action == "rejouer":
                    nom = b.get("nom")
                    if nom not in GESTES:
                        return self._json({"ok": False, "error": "geste inconnu"})
                    for side, pos in GESTES[nom].items():
                        w = WORKERS.get(side)
                        if w:
                            if w.teach:      # sinon la boucle de suivi écrase la consigne
                                w.send("teach", False)
                            # séquencé : sinon l'index et le pouce se bloquent l'un l'autre
                            w.send("positions_seq", pos)
                    return self._json({"ok": True, "positions": GESTES[nom]})
                return self._json({"ok": False, "error": f"action inconnue: {action}"})

        if self.path == "/api/record":
            if b.get("action") == "start":
                for w in WORKERS.values():
                    w.start_recording()
                return self._json({"recording": True, "n": 0})
            return self._json(_arreter_enregistrement())

        if self.path == "/api/save":
            # Enregistrement encore en cours : on l'arrête et on sauvegarde CELUI-LÀ.
            # C'est ce que l'utilisateur attend, et ça évite d'écrire le buffer précédent.
            if any(w.is_recording() for w in WORKERS.values()):
                _arreter_enregistrement()

            global _LOG_ID_SAUVE
            with _LOCK:
                log = {k: list(v) for k, v in DERNIER_LOG.items()}
                deja = (_LOG_ID_SAUVE == _LOG_ID)
            if not log:
                return self._json({"ok": False, "error": "rien à sauvegarder — "
                                                         "lance un enregistrement d'abord"})
            if deja:
                return self._json({"ok": False, "error":
                                   "cet enregistrement a déjà été sauvegardé. Refais un "
                                   "cycle ⏺ Démarrer → ⏹ Arrêter, sinon tu réécrirais "
                                   "les mêmes données sous un autre nom."})
            nom = os.path.basename((b.get("filename") or "").strip()) or "log_mains.pkl"
            chemin = os.path.abspath(nom)
            try:
                hc.sauvegarder(chemin, {
                    "date": datetime.now().isoformat(timespec="seconds"),
                    "poll_hz": POLL_HZ,
                    "finger_order": hc.FINGER_NAMES,
                    "position_range": "0-2000, 0=ouvert 2000=fermé",
                    "angle_range": "0-1000, 1000=ouvert 0=fermé",
                    "force_range": "-4000 à 4000 grammes",
                    "hand_ip_mapping": dict(hc.HAND_IPS),
                    "hand_ip_mapping_verified": True,  # vérifié physiquement 2026-08-05
                    "poses": POSES,
                    "frames": log,
                })
            except Exception as e:
                return self._json({"ok": False, "error": str(e)})
            with _LOCK:
                _LOG_ID_SAUVE = _LOG_ID
            n = max((len(v) for v in log.values()), default=0)
            # Un enregistrement figé est presque toujours une erreur de manip : on le dit.
            amp = {s: amplitude(f) for s, f in log.items()}
            fige = all(max(a or [0]) <= 2 for a in amp.values())
            return self._json({"ok": True, "path": chemin, "n": n,
                               "amplitude": amp, "fige": fige})

        self._json({"error": "route inconnue"}, 404)


def main():
    ap = argparse.ArgumentParser(description="Interface web mains Inspire")
    ap.add_argument("--hand", choices=["r", "l", "both"], default="both")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--bind", default="0.0.0.0")
    args = ap.parse_args()

    sides = {"r": ["right"], "l": ["left"], "both": ["right", "left"]}[args.hand]
    vivants, morts = demarrer_workers(sides)
    for side, err in morts:
        print(f"[{side}] {err}", file=sys.stderr)
    if not vivants:
        print("Aucune main joignable — vérifie le réseau 192.168.123.x", file=sys.stderr)
        return 1
    for w in vivants:
        WORKERS[w.side] = w

    # Reprend les gestes déjà capturés pour pouvoir compléter un fichier existant
    # au lieu de l'écraser au premier nouveau geste.
    if os.path.exists(FICHIER_GESTES):
        try:
            GESTES.update(hc.charger(FICHIER_GESTES).get("gestes") or {})
            print(f"{len(GESTES)} geste(s) repris de {FICHIER_GESTES} : {', '.join(sorted(GESTES))}")
        except Exception as e:
            print(f"⚠ {FICHIER_GESTES} illisible ({e}) — il sera écrasé au 1er geste", file=sys.stderr)

    try:
        srv = ThreadingHTTPServer((args.bind, args.port), Handler)
    except OSError as e:
        # L'arrêt propre relâche les mains puis joint les workers : compter ~2 s
        # avant de pouvoir relancer sur le même port.
        print(f"Port {args.port} indisponible ({e}). Soit un serveur tourne encore "
              f"(attends 2 s après le Ctrl-C, ou `ss -ltnp | grep :{args.port}`), "
              f"soit choisis --port autre.", file=sys.stderr)
        for w in WORKERS.values():
            w.shutdown()
        return 1

    print(f"Mains connectées : {', '.join(WORKERS)}")
    print(f"Interface : http://{args.bind}:{args.port}  (Ctrl-C pour arrêter)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\narrêt…")
    finally:
        # Repasse les mains en rigide avant de rendre la main, sinon elles restent molles.
        for w in WORKERS.values():
            if w.teach:
                w.send("teach", False)
        import time
        time.sleep(0.4)
        for w in WORKERS.values():
            w.shutdown()
        for w in WORKERS.values():
            w.join(timeout=1.5)
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
