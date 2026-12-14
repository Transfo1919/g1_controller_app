"""
Couche 2 — serveur API custom, à faire tourner sur le PC de développement
embarqué du G1 (Jetson, joint via SSH sur le port custom configuré).

GET /gestures : scanne récursivement GESTURES_ROOT (un sous-dossier par
catégorie/origine — ACCAD_retargeted, kungfu_retargeted, video2robt,
mains...) et renvoie les métadonnées réelles de chaque .pkl.

WS /ws, commande "play_gesture" : lance réellement
    python3.8 play_motion.py <categorie>/<fichier>.pkl
dans GESTURES_ROOT, en arrière-plan, protégé par un verrou pour ne jamais
lancer deux lectures en même temps sur le robot physique.

Lancer :
    pip install fastapi "uvicorn[standard]"
    export G1_GESTURES_ROOT=/home/unitree/g1_motions_validated
    uvicorn server:app --host 0.0.0.0 --port 8080
"""
import asyncio
import json
import os
import pickle
import signal
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.responses import FileResponse

import hands_bridge

app = FastAPI(title="G1 Controller API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dossier racine réel des gestes validés sur le robot.
GESTURES_ROOT = Path(os.environ.get("G1_GESTURES_ROOT", "/home/unitree/g1_motions_validated"))

# Interpréteur utilisé par play_motion.py ET read_state.py (dépendent de
# unitree_lerobot / SDK DDS, qui n'existe que sous python3.8 d'après le script).
PYTHON_BIN = os.environ.get("G1_PYTHON_BIN", "python3.8")

# Interface réseau vers le robot (ex: eth0) — nécessaire pour ChannelFactoryInitialize
# dans read_state.py. À vérifier sur le Jetson avec `ip addr`.
NETWORK_INTERFACE = os.environ.get("G1_NETWORK_INTERFACE", "eth0")

# Un seul mouvement à la fois sur le robot physique.
_play_lock = asyncio.Lock()
_last_play_result: Optional[dict] = None

# Dernier échantillon reçu de read_state.py (batterie, températures) — mis
# à jour en continu par _telemetry_reader_loop().
_latest_telemetry: dict = {}

EXCLUDED_DIRS = {"__pycache__"}


def _read_pkl_metadata(path: Path) -> Optional[dict]:
    try:
        with open(path, "rb") as f:
            data = pickle.load(f)
        fps = float(data.get("fps", 30.0))
        num_frames = int(data.get("num_frames", 0))
        duration_ms = int(round(num_frames / fps * 1000)) if fps > 0 else 0
        return {
            "duration_ms": duration_ms,
            "robot_type": data.get("robot_type", "inconnu"),
            "dof": int(data["dof_pos"].shape[1]) if "dof_pos" in data else None,
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/gestures")
def list_gestures(category: Optional[str] = None):
    """Sans paramètre `category` : liste TOUS les sous-dossiers de
    GESTURES_ROOT (une catégorie = un sous-dossier, ex: video2robt,
    ACCAD_retargeted...). Avec `category` : filtre sur un seul.
    """
    if not GESTURES_ROOT.is_dir():
        return []

    subdirs = [d for d in GESTURES_ROOT.iterdir() if d.is_dir() and d.name not in EXCLUDED_DIRS]
    if category:
        subdirs = [d for d in subdirs if d.name == category]

    results = []
    for cat_dir in sorted(subdirs):
        for pkl_path in sorted(cat_dir.glob("*.pkl")):
            meta = _read_pkl_metadata(pkl_path)
            rel_path = f"{cat_dir.name}/{pkl_path.name}"  # ex: video2robt/victory_pose.pkl
            if meta is None or "error" in meta:
                results.append({
                    "id": rel_path,
                    "name": pkl_path.stem.replace("_", " ").title(),
                    "category": cat_dir.name,
                    "pkl_filename": pkl_path.name,
                    "duration_ms": 0,
                    "source": "manuel",
                    "tags": ["erreur de lecture"],
                })
                continue
            results.append({
                "id": rel_path,
                "name": pkl_path.stem.replace("_", " ").title(),
                "category": cat_dir.name,
                "pkl_filename": pkl_path.name,
                "duration_ms": meta["duration_ms"],
                "source": "gmr",
                "tags": [f"{meta['dof']} DoF"] if meta.get("dof") else [],
            })
    return results
@app.get("/hand_gestures")
def list_hand_gestures():
    """Liste les gestes de mains prédéfinis, lus directement dans
    gestes_mains.pkl via hand_control.py — jamais codés en dur ici, pour
    rester synchronisé si tu ajoutes/retires un geste plus tard.
    """
    if hands_bridge.hc is None:
        return []
    try:
        data = hands_bridge.hc.charger_gestes()
        return sorted(data.keys())
    except Exception as e:
        print(f"[hand_gestures] erreur de lecture : {e}")
        return []


# --- Pinces (servos MG996R) -------------------------------------------------
# Les pinces remplacent les mains Inspire. Elles sont pilotées par un Arduino
# branché en USB sur la Thor ; seul ~/pince/pince_service.py (Thor, port 8610)
# parle à la carte. Ici on ne fait que relayer, en demandant un état précis
# (ouvrir / fermer) plutôt qu'une bascule, pour ne jamais supposer l'état actuel.
PINCE_URL = os.environ.get("G1_PINCE_URL", "http://192.168.123.166:8610")
_ETATS_PINCE = {"OPEN": "ouverte", "CLOSED": "fermee"}


def _appel_pince(chemin: str) -> str:
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(f"{PINCE_URL}{chemin}", timeout=6) as r:
            return r.read().decode(errors="replace").strip()
    except urllib.error.HTTPError as e:
        raise HTTPException(status_code=503, detail=e.read().decode(errors="replace").strip())
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"service des pinces injoignable sur la Thor ({e})")


def _lire_etats(reponse: str) -> dict:
    """"G OPEN D CLOSED" ou "G OPEN" -> {"gauche": "ouverte", "droite": "fermee"}"""
    mots, etats = reponse.split(), {}
    for cote, nom in (("G", "gauche"), ("D", "droite")):
        if cote in mots and mots.index(cote) + 1 < len(mots):
            etats[nom] = _ETATS_PINCE.get(mots[mots.index(cote) + 1])
    if not etats:
        raise HTTPException(status_code=503, detail=f"réponse inattendue de l'Arduino : {reponse!r}")
    return etats


@app.get("/pinces")
async def etat_pinces():
    """État des deux pinces, sans les bouger."""
    rep = await asyncio.get_event_loop().run_in_executor(None, _appel_pince, "/pinces")
    return _lire_etats(rep)


@app.post("/pinces/{cote}/{action}")
async def commander_pince(cote: str, action: str):
    """cote : gauche | droite ; action : ouvrir | fermer. Rend l'état réel des pinces."""
    if cote not in ("gauche", "droite") or action not in ("ouvrir", "fermer"):
        raise HTTPException(status_code=404, detail="attendu /pinces/gauche|droite/ouvrir|fermer")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _appel_pince, f"/pince/{cote}/{action}")
    rep = await loop.run_in_executor(None, _appel_pince, "/pinces")
    return _lire_etats(rep)


# --- Agent vocal G1 i-interim (main.py) -------------------------------------
# Lancé uniquement à la demande depuis l'app (jamais au démarrage), un seul à la
# fois : micro et haut-parleur ne se partagent pas. Un agent lancé à la main en
# SSH est aussi reconnu (recherche du processus), et peut être arrêté d'ici.
AGENT_MAIN = os.environ.get("G1_AGENT_MAIN", "/home/unitree/g1_agent_interim/main.py")
AGENT_CWD = os.environ.get("G1_AGENT_CWD", "/home/unitree/unitree_sdk2_python")
AGENT_LOG = Path(os.environ.get("G1_AGENT_LOG", "/tmp/g1_agent.log"))
AGENT_MODES = {"iinterim": "Agence i-interim", "cdg": "Terminal 2F CDG", "daneel": "Interprète fr / zh"}
_agent_lock = asyncio.Lock()


def _agent_en_cours() -> Optional[dict]:
    """Processus main.py de l'agent s'il tourne : {"pid", "mode"} (mode None si non précisé)."""
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            args = (d / "cmdline").read_bytes().decode(errors="replace").split("\0")
        except OSError:
            continue
        if not any(a == AGENT_MAIN or a.endswith("g1_agent_interim/main.py") for a in args):
            continue
        mode = args[args.index("--mode") + 1] if "--mode" in args[:-1] else None
        return {"pid": int(d.name), "mode": mode}
    return None


def _etat_agent() -> dict:
    p = _agent_en_cours()
    return {"actif": p is not None, "mode": p["mode"] if p else None, "pid": p["pid"] if p else None,
            "modes": AGENT_MODES}


@app.get("/agent")
def etat_agent():
    return _etat_agent()


@app.post("/agent/lancer/{mode}")
async def lancer_agent(mode: str):
    if mode not in AGENT_MODES:
        raise HTTPException(status_code=404, detail=f"mode inconnu, attendu : {', '.join(AGENT_MODES)}")
    async with _agent_lock:
        p = _agent_en_cours()
        if p:
            raise HTTPException(status_code=409, detail=f"l'agent tourne déjà (mode {p['mode']}), arrêtez-le d'abord")
        log = open(AGENT_LOG, "ab")
        await asyncio.create_subprocess_exec(
            PYTHON_BIN, AGENT_MAIN, "--mode", mode, cwd=AGENT_CWD,
            stdout=log, stderr=asyncio.subprocess.STDOUT, start_new_session=True,
        )
        log.close()
        for _ in range(20):                      # le processus apparaît en quelques dixièmes de seconde
            if _agent_en_cours():
                break
            await asyncio.sleep(0.1)
    return _etat_agent()


@app.post("/agent/arreter")
async def arreter_agent():
    """Ctrl+C (SIGINT) pour un arrêt propre, puis SIGTERM si l'agent ne s'est pas arrêté en 8 s."""
    async with _agent_lock:
        p = _agent_en_cours()
        if not p:
            return _etat_agent()
        for sig, attente in ((signal.SIGINT, 8.0), (signal.SIGTERM, 4.0)):
            try:
                os.kill(p["pid"], sig)
            except ProcessLookupError:
                break
            for _ in range(int(attente * 10)):
                if not _agent_en_cours():
                    return _etat_agent()
                await asyncio.sleep(0.1)
    return _etat_agent()


@app.get("/sdk_actions")
def list_sdk_actions():
    """Actions prédéfinies LocoClient — liste fixe (pas scannée sur
    disque, contrairement aux gestes .pkl). `reliable=False` signale les
    actions dont le déclenchement SDK n'est pas garanti sur tous les
    firmwares (voir avertissement dans sdk_actions.py).
    """
    unreliable = {"wave_hand", "wave_hand_turn", "shake_hand"}
    labels = {
        "damp": "Damp (relâchement doux)",
        "squat_to_standup": "Debout (depuis accroupi)",
        "standup_to_squat": "S'accroupir",
        "low_stand": "Position basse",
        "high_stand": "Position haute",
        "zero_torque": "Couple nul",
        "wave_hand": "Salut de la main",
        "wave_hand_turn": "Salut + demi-tour",
        "shake_hand": "Serrer la main",
        "lie_to_standup": "Se relever (allongé)",
    }
    from sdk_actions import ACTIONS
    return [
        {"name": name, "label": labels.get(name, name), "reliable": name not in unreliable}
        for name in sorted(ACTIONS.keys())
    ]


# Interpréteur conda env "lerobot" — seul avec mujoco + unitree_lerobot
# importables ensemble (voir état des lieux du 2026-08-17). Utilisé
# uniquement pour le rendu vidéo des previews, rien d'autre.
LEROBOT_PYTHON = os.environ.get(
    "G1_LEROBOT_PYTHON", "/home/unitree/miniconda3/envs/lerobot/bin/python"
)
PREVIEW_CACHE_DIR = Path(__file__).parent / "preview_cache"
PREVIEW_CACHE_DIR.mkdir(exist_ok=True)
_generating_previews: set = set()  # gesture_id en cours de rendu, pour ne jamais dupliquer le travail


CAMERA_CHOICES = ["face", "trois_quarts", "profil", "dessus"]
DEFAULT_CAMERA = "trois_quarts"


def _preview_cache_path(category: str, filename: str, camera: str) -> Path:
    stem = Path(filename).stem
    safe = f"{category}__{stem}__{camera}".replace("/", "_")
    return PREVIEW_CACHE_DIR / f"{safe}.mp4"


@app.get("/gestures/preview_status")
def preview_status(category: str, filename: str, camera: str = DEFAULT_CAMERA):
    gesture_id = f"{category}/{filename}/{camera}"
    path = _preview_cache_path(category, filename, camera)
    return {
        "ready": path.is_file(),
        "generating": gesture_id in _generating_previews,
    }


@app.post("/gestures/generate_preview")
async def generate_preview(category: str, filename: str, camera: str = DEFAULT_CAMERA):
    if camera not in CAMERA_CHOICES:
        raise HTTPException(status_code=400, detail=f"caméra invalide, valeurs possibles : {CAMERA_CHOICES}")
    gesture_id = f"{category}/{filename}/{camera}"
    cache_path = _preview_cache_path(category, filename, camera)
    if cache_path.is_file():
        return {"status": "ready"}
    if gesture_id in _generating_previews:
        return {"status": "generating"}

    src_path = GESTURES_ROOT / category / filename
    if not src_path.is_file():
        raise HTTPException(status_code=404, detail="fichier .pkl introuvable")

    _generating_previews.add(gesture_id)

    async def _render():
        try:
            tmp_path = cache_path.with_suffix(".tmp.mp4")
            env = os.environ.copy()
            env["MUJOCO_GL"] = "egl"  # rendu headless, sans écran — sinon mujoco.Renderer() plante
            proc = await asyncio.create_subprocess_exec(
                LEROBOT_PYTHON, "render_gesture_video.py", str(src_path), str(tmp_path), camera,
                cwd=str(Path(__file__).parent),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            out, _ = await proc.communicate()
            if proc.returncode == 0 and tmp_path.is_file():
                tmp_path.rename(cache_path)
            else:
                print(f"[render_gesture_video.py] échec pour {gesture_id} : "
                      f"{out.decode(errors='replace')[-1000:]}")
        finally:
            _generating_previews.discard(gesture_id)

    asyncio.create_task(_render())
    return {"status": "started"}


@app.get("/gestures/preview_video")
def preview_video(category: str, filename: str, camera: str = DEFAULT_CAMERA):
    path = _preview_cache_path(category, filename, camera)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="pas encore généré — appelle /gestures/generate_preview d'abord")
    return FileResponse(path, media_type="video/mp4")


@app.get("/arm_gestures")
def list_arm_gestures():
    """Gestes haut niveau (G1ArmActionClient.ExecuteAction) — liste fixe,
    codes vérifiés par l'utilisateur sur le robot réel (arm_action_gestures.py)."""
    labels = {
        'saluer': 'Saluer', 'serrer_main': 'Serrer la main', 'tope_la': 'Tope là',
        'calin': 'Câlin', 'grande_salutation': 'Grande salutation', 'applaudir': 'Applaudir',
        'bisou_gauche': 'Bisou (gauche)', 'bisou_droit': 'Bisou (droite)',
        'bisou_deux_mains': 'Bisou (deux mains)', 'coeur': 'Cœur', 'coeur_droit': 'Cœur (droite)',
        'mains_levees': 'Mains levées (interactif)', 'main_droite_levee': 'Main droite levée',
        'rayons_x': 'Rayons X', 'refus': 'Refus',
    }
    from arm_action_gestures import ACTION_MAP
    return [{"name": n, "label": labels.get(n, n), "interactive": n == "mains_levees"}
            for n in sorted(ACTION_MAP.keys())]


# --- Caméras ------------------------------------------------------------------
# Toutes les caméras (ugreen, RealSense, nez, mains) sont branchées sur la Thor.
# Le service ~/cam_service/cam_service.py y diffuse chacune en MJPEG à la
# demande (port 8620) ; ici on ne fait que relayer vers l'app.
CAMERAS_URL = os.environ.get("G1_CAMERAS_URL", "http://192.168.123.166:8620")


@app.get("/camera/status")
def camera_status():
    """[{"nom", "libelle", "branchee", "active"}] tel que la Thor le voit."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"{CAMERAS_URL}/cameras", timeout=4) as r:
            return json.loads(r.read())
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"service caméras injoignable sur la Thor ({e})")


@app.get("/camera/stream")
def camera_stream(source: str):
    import urllib.error
    import urllib.parse
    import urllib.request
    try:
        r = urllib.request.urlopen(f"{CAMERAS_URL}/flux/{urllib.parse.quote(source)}", timeout=6)
    except urllib.error.HTTPError as e:
        raise HTTPException(status_code=e.code, detail=e.read().decode(errors="replace"))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"service caméras injoignable sur la Thor ({e})")

    def relais():
        # L'app qui part ferme ce générateur, ce qui ferme la connexion vers
        # la Thor : la caméra y est alors relâchée.
        try:
            while True:
                bloc = r.read1(65536)
                if not bloc:
                    break
                yield bloc
        finally:
            r.close()

    return StreamingResponse(relais(), media_type=r.headers.get("Content-Type"))


@app.get("/health")
def health():
    return {"status": "ok", "gestures_root": str(GESTURES_ROOT), "last_play": _last_play_result}


# ---------------------------------------------------------------------------
# WebSocket état + commandes
# ---------------------------------------------------------------------------
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    state_task = asyncio.create_task(_send_state_loop(websocket))
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            await _handle_command(msg, websocket)
    except WebSocketDisconnect:
        pass
    finally:
        state_task.cancel()


# Interpréteur qui a pyrealsense2 (système ou un env conda existant —
# teleimager/unitree-vision/vlm en ont tous une version, voir le find
# du 2026-08-18). Système par défaut, ajustable via variable d'env si
# ce n'est pas le bon.
REALSENSE_PYTHON = os.environ.get("G1_REALSENSE_PYTHON", "/home/unitree/miniconda3/envs/teleimager/bin/python")


@app.on_event("startup")
async def _startup():
    """Lance read_state.py et realsense_capture.py en arrière-plan, une
    seule fois, pour toute la durée de vie du serveur — pas un
    subprocess par requête."""
    asyncio.create_task(_telemetry_reader_loop())
    # realsense_capture.py n'est plus lancé : la RealSense est sur la Thor,
    # servie par /camera/stream comme les autres caméras.
    hands_bridge.start()


async def _realsense_capture_loop():
    """Relance realsense_capture.py s'il plante — même logique de
    supervision que _telemetry_reader_loop."""
    while True:
        try:
            proc = await asyncio.create_subprocess_exec(
                REALSENSE_PYTHON, "realsense_capture.py",
                cwd=str(Path(__file__).parent),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            async for line in proc.stdout:
                print(f"[realsense_capture.py] {line.decode(errors='replace').rstrip()}")
            await proc.wait()
        except FileNotFoundError:
            print(f"[realsense_capture.py] introuvable ou {REALSENSE_PYTHON} absent — flux RealSense indisponible")
        except Exception as e:
            print(f"[realsense_capture.py] erreur : {e}")
        await asyncio.sleep(5)


async def _telemetry_reader_loop():
    """Lit en continu les lignes JSON imprimées par read_state.py (autre
    interpréteur/environnement, comme play_motion.py) et les stocke dans
    _latest_telemetry pour que _send_state_loop les relaie à l'app.
    Si le script plante ou n'est pas dispo, on le note et on continue sans
    bloquer le reste du serveur (gestes/health restent fonctionnels).
    """
    global _latest_telemetry
    while True:
        try:
            proc = await asyncio.create_subprocess_exec(
                PYTHON_BIN, "read_state.py", NETWORK_INTERFACE, "--hz", "2",
                cwd=str(Path(__file__).parent),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                try:
                    _latest_telemetry = json.loads(line.decode())
                except json.JSONDecodeError:
                    continue
            # Le process s'est arrêté (crash ou fin) : on log stderr et on
            # retente dans quelques secondes plutôt que d'abandonner.
            err = await proc.stderr.read()
            if err:
                print(f"[read_state.py] {err.decode(errors='replace')[-1000:]}")
        except FileNotFoundError:
            print(f"[read_state.py] introuvable ou {PYTHON_BIN} absent — télémétrie indisponible")
        except Exception as e:
            print(f"[read_state.py] erreur : {e}")
        await asyncio.sleep(5)


async def _send_state_loop(websocket: WebSocket):
    while True:
        hands = hands_bridge.get_state()
        await websocket.send_text(json.dumps({
            "type": "state",
            "data": {
                "latency_ms": 20,
                # battery_percent réel si le firmware l'expose (voir
                # read_state.py), sinon on retombe sur la tension brute
                # convertie en une estimation grossière (0% à 46V, 100% à
                # 54V — À CALIBRER avec les vraies bornes de ton pack, ce
                # sont des valeurs plausibles non vérifiées officiellement).
                "battery_percent": _battery_percent(),
                "mode": "play_gesture opérationnel" if _last_play_result is None
                        else f"dernier geste: {_last_play_result.get('status')}",
                "joint_temps_c": _latest_telemetry.get("joint_temps_c", {}),
                "balancing_active": True,  # sport mode toujours actif (jambes gérées par le contrôleur embarqué)
                "arms_enabled": False,
                "left_hand": hands.get("left"),
                "right_hand": hands.get("right"),
            },
        }))
        await asyncio.sleep(1)


def _battery_percent() -> Optional[float]:
    """Retourne None si aucune source de batterie n'a répondu — testé sur
    ce robot : ni LowState_ (unitree_hg) ni rt/sportmodestate ne publient
    d'info batterie. Mieux vaut l'app affiche "indisponible" qu'un chiffre
    inventé.
    """
    return _latest_telemetry.get("battery_percent")



# Sous-processus play_motion.py actuellement en cours (None si aucun) —
# suivi séparément du lock pour qu'emergency_stop puisse le signaler
# immédiatement, sans attendre.
_current_play_proc: Optional[asyncio.subprocess.Process] = None

_walk_lock = asyncio.Lock()
_current_walk_proc: Optional[asyncio.subprocess.Process] = None
_arm_gesture_lock = asyncio.Lock()
_current_arm_gesture_proc: Optional[asyncio.subprocess.Process] = None
_current_sdk_proc: Optional[asyncio.subprocess.Process] = None


async def _handle_command(msg: dict, websocket: WebSocket):
    global _last_play_result, _current_play_proc, _current_walk_proc, _current_arm_gesture_proc, _current_sdk_proc
    msg_type = msg.get("type")

    if msg_type == "play_gesture":
        rel_path = msg.get("gesture_id")  # ex: "video2robt/victory_pose.pkl"
        if not rel_path:
            return
        if _play_lock.locked():
            await websocket.send_text(json.dumps({
                "type": "play_gesture_result",
                "gesture_id": rel_path,
                "status": "refusé : un mouvement est déjà en cours sur le robot",
            }))
            return

        async def _run():
            global _last_play_result, _current_play_proc
            async with _play_lock:
                await websocket.send_text(json.dumps({
                    "type": "play_gesture_result", "gesture_id": rel_path, "status": "en cours",
                }))
                # Bras uniquement : les jambes et la taille restent toujours au
                # contrôleur d'équilibre embarqué (jambes et taille retirées le 2026-12-14).
                cmd = [PYTHON_BIN, "play_motion.py", rel_path]
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    cwd=str(GESTURES_ROOT),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                )
                _current_play_proc = proc
                try:
                    out, _ = await proc.communicate()
                finally:
                    _current_play_proc = None
                if proc.returncode == 0:
                    status = "terminé"
                elif proc.returncode in (-signal.SIGINT, 130):
                    status = "arrêté (emergency_stop)"
                else:
                    status = f"erreur (code {proc.returncode})"
                _last_play_result = {
                    "gesture_id": rel_path,
                    "status": status,
                    "output_tail": out.decode(errors="replace")[-2000:],
                }
                try:
                    await websocket.send_text(json.dumps({
                        "type": "play_gesture_result", **_last_play_result,
                    }))
                except Exception:
                    pass  # le client a pu se déconnecter pendant la lecture

        asyncio.create_task(_run())

    elif msg_type == "walk":
        forward = float(msg.get("forward", 0.0))
        lateral = float(msg.get("lateral", 0.0))
        rotation = float(msg.get("rotation", 0.0))
        # Un appel Move() par changement de direction : le RPC LocoClient
        # renvoie vite (pas de boucle bloquante comme play_motion.py), donc
        # pas besoin du _play_lock ici — mais on garde un lock DÉDIÉ pour
        # ne jamais avoir deux subprocess walk_control.py qui s'exécutent
        # en même temps (ordre des consignes important).
        async with _walk_lock:
            proc = await asyncio.create_subprocess_exec(
                PYTHON_BIN, "walk_control.py",
                "--forward", str(forward), "--lateral", str(lateral), "--rotation", str(rotation),
                cwd=str(Path(__file__).parent),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            _current_walk_proc = proc
            out, _ = await proc.communicate()
            _current_walk_proc = None
            if proc.returncode != 0:
                print(f"[walk_control.py] échec : {out.decode(errors='replace')[-500:]}")

    elif msg_type == "arm_gesture":
        name = msg.get("name")
        if not name:
            return
        # Même garde-fou que ton arm_sdk.is_holding() : jamais un geste
        # haut niveau (ExecuteAction) pendant qu'un play_motion.py tient
        # les bras via rt/arm_sdk — les deux se disputeraient l'actionneur.
        if _current_play_proc is not None and _current_play_proc.returncode is None:
            try:
                await websocket.send_text(json.dumps({
                    "type": "arm_gesture_result", "name": name,
                    "status": "refusé : un mouvement play_motion.py est en cours",
                }))
            except Exception:
                pass
            return
        async with _arm_gesture_lock:
            try:
                await websocket.send_text(json.dumps({
                    "type": "arm_gesture_result", "name": name, "status": "en cours",
                }))
            except Exception:
                pass
            proc = await asyncio.create_subprocess_exec(
                PYTHON_BIN, "arm_action_gestures.py", name,
                cwd=str(Path(__file__).parent),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            _current_arm_gesture_proc = proc
            out, _ = await proc.communicate()  # jusqu'à 60s pour "mains_levees", c'est voulu
            _current_arm_gesture_proc = None
            status = "terminé" if proc.returncode == 0 else f"erreur (code {proc.returncode})"
            try:
                await websocket.send_text(json.dumps({
                    "type": "arm_gesture_result", "name": name, "status": status,
                    "output_tail": out.decode(errors="replace")[-800:],
                }))
            except Exception:
                pass

    elif msg_type == "release_arm_gesture":
        # Débloque un "mains_levees" en cours — voir RELEASE_SENTINEL dans
        # arm_action_gestures.py, qui poll ce fichier pendant qu'il attend.
        try:
            Path("/tmp/g1_release_bras.flag").touch()
        except Exception as e:
            print(f"[release_arm_gesture] échec : {e}")

    elif msg_type == "sdk_action":
        action = msg.get("action")
        if not action:
            return
        async with _walk_lock:  # même verrou que walk : évite un conflit d'ordre des consignes LocoClient
            proc = await asyncio.create_subprocess_exec(
                PYTHON_BIN, "sdk_actions.py", action,
                cwd=str(Path(__file__).parent),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            _current_sdk_proc = proc
            out, _ = await proc.communicate()
            _current_sdk_proc = None
            status = "envoyé" if proc.returncode == 0 else f"erreur (code {proc.returncode})"
            try:
                await websocket.send_text(json.dumps({
                    "type": "sdk_action_result", "action": action, "status": status,
                    "output_tail": out.decode(errors="replace")[-800:],
                }))
            except Exception:
                pass

    elif msg_type == "hand_gesture":
        name = msg.get("name")
        if not name:
            return
        side = msg.get("side")  # None = deux mains, "left"/"right" = une seule
        loop = asyncio.get_event_loop()
        # hand_control.appliquer_geste() est bloquant (~4s, séquençage
        # pouce/doigts) — on le sort de l'event loop via un thread pour ne
        # pas geler le reste du serveur (état, autres commandes) pendant ce temps.
        result = await loop.run_in_executor(None, hands_bridge.apply_gesture, name, side)
        try:
            await websocket.send_text(json.dumps({"type": "hand_gesture_result", **result}))
        except Exception:
            pass

    elif msg_type == "emergency_stop":
        result = {"stopped_play_motion": False, "stopped_walk": False,
                  "stopped_arm_gesture": False, "stopped_sdk_action": False,
                  "hand_gesture_note": None}

        if _current_sdk_proc is not None and _current_sdk_proc.returncode is None:
            # Contrairement à play_motion.py/arm_action_gestures.py, les
            # actions sdk_action.py sont des appels RPC ponctuels (Damp,
            # HighStand, etc.) — rien n'est "tenu en continu" comme avec
            # arm_sdk, donc interrompre est intrinsèquement sûr, pas besoin
            # d'un chemin de relâchement spécial.
            _current_sdk_proc.send_signal(signal.SIGINT)
            try:
                await asyncio.wait_for(_current_sdk_proc.wait(), timeout=5.0)
                result["stopped_sdk_action"] = True
            except asyncio.TimeoutError:
                _current_sdk_proc.kill()
                result["stopped_sdk_action"] = "forcé (SIGKILL)"

        if _current_arm_gesture_proc is not None and _current_arm_gesture_proc.returncode is None:
            # SIGINT -> capté par le try/except KeyboardInterrupt de
            # arm_action_gestures.py, qui envoie quand même RESET_CODE
            # avant de sortir (pas un abandon brutal en pose figée).
            _current_arm_gesture_proc.send_signal(signal.SIGINT)
            try:
                await asyncio.wait_for(_current_arm_gesture_proc.wait(), timeout=8.0)
                result["stopped_arm_gesture"] = True
            except asyncio.TimeoutError:
                _current_arm_gesture_proc.kill()
                result["stopped_arm_gesture"] = "forcé (SIGKILL, reset sauté)"

        if _current_play_proc is not None and _current_play_proc.returncode is None:
            # SIGINT déclenche le chemin d'urgence déjà codé dans
            # play_motion.py (Ctrl-C -> release_arms(), relâchement doux
            # sur 2.5s). C'est ce chemin, pas un SIGKILL, qui est sûr.
            _current_play_proc.send_signal(signal.SIGINT)
            try:
                await asyncio.wait_for(_current_play_proc.wait(), timeout=8.0)
                result["stopped_play_motion"] = True
            except asyncio.TimeoutError:
                # N'est jamais arrivé en test, mais s'il ne répond pas au
                # SIGINT dans un délai large, SIGKILL en dernier recours —
                # ATTENTION : saute release_arms(), pas garanti sûr, juste
                # moins pire que de laisser tourner un process qui ignore
                # les signaux.
                _current_play_proc.kill()
                result["stopped_play_motion"] = "forcé (SIGKILL, release_arms() sauté)"

        # Marche : Move(0,0,0) immédiat, sans attendre le _walk_lock — une
        # commande d'arrêt ne doit jamais faire la queue derrière une
        # commande de mouvement en cours.
        stop_proc = await asyncio.create_subprocess_exec(
            PYTHON_BIN, "walk_control.py", "--stop",
            cwd=str(Path(__file__).parent),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await stop_proc.communicate()
        result["stopped_walk"] = stop_proc.returncode == 0

        if hands_bridge._gesture_lock.locked():
            # Pas d'interruption propre possible : hand_control.appliquer_geste()
            # est un appel Modbus bloquant en plein séquençage pouce/doigts.
            # On le signale honnêtement plutôt que de prétendre l'avoir stoppé.
            result["hand_gesture_note"] = "un geste de main est en cours et ne peut pas être interrompu proprement"

        try:
            await websocket.send_text(json.dumps({"type": "emergency_stop_result", **result}))
        except Exception:
            pass
