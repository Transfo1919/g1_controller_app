"""
read_state.py — Lit en continu l'état bas niveau du G1 (rt/lowstate) et
imprime une ligne JSON par échantillon sur stdout, pour que server.py
(FastAPI, autre environnement Python) puisse la consommer sans avoir
besoin d'unitree_sdk2py installé dans SON venv.

Même logique d'environnement que play_motion.py : à lancer avec le même
python3.8 / mêmes dépendances (unitree_lerobot sur le PYTHONPATH).

    python3.8 read_state.py <interface_reseau> [--hz 2]

Sortie, une ligne JSON par échantillon :
    {"joint_temps_c": {"L_LEG_HIP_PITCH": 36.0, ...}, "power_v": 53.2}

⚠ Le champ batterie exact (pourcentage direct vs tension à convertir)
dépend de la version du message LowState_ de ce firmware — je n'ai pas pu
le vérifier avec certitude. Ce script imprime `power_v` (tension brute,
documentée) et tente `bms_state`/`soc` s'ils existent sur ce message ; à
toi de vérifier lequel est réellement peuplé sur ton robot (voir le bloc
DEBUG_FIELDS ci-dessous, à activer une fois pour lister les attributs
disponibns réels de LowState_ sur ton firmware).
"""
import sys
import json
import time
import argparse

sys.path.insert(0, "/home/unitree/unitree_lerobot")

from unitree_sdk2py.core.channel import ChannelSubscriber, ChannelFactoryInitialize  # noqa: E402
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowState_  # noqa: E402

# SportModeState_ (position/vitesse/état de marche) — tenté en complément
# pour la batterie, absente de LowState_ côté G1/unitree_hg (confirmé :
# LowState_ n'a ni bms_state ni power_v sur ce firmware, contrairement à
# unitree_go utilisé par Go2/B2/H1). Le nom du module exact peut varier
# selon la version du SDK, d'où le double essai.
try:
    from unitree_sdk2py.idl.unitree_hg.msg.dds_ import SportModeState_
except ImportError:
    try:
        from unitree_sdk2py.idl.unitree_go.msg.dds_ import SportModeState_
    except ImportError:
        SportModeState_ = None

# Même ordre que g1_joints.dart (G1_29_JointIndex : 0-11 jambes, 12-14
# taille, 15-28 bras).
JOINT_NAMES = [
    "L_LEG_HIP_PITCH", "L_LEG_HIP_ROLL", "L_LEG_HIP_YAW", "L_LEG_KNEE",
    "L_LEG_ANKLE_PITCH", "L_LEG_ANKLE_ROLL",
    "R_LEG_HIP_PITCH", "R_LEG_HIP_ROLL", "R_LEG_HIP_YAW", "R_LEG_KNEE",
    "R_LEG_ANKLE_PITCH", "R_LEG_ANKLE_ROLL",
    "WAIST_YAW", "WAIST_ROLL", "WAIST_PITCH",
    "L_SHOULDER_PITCH", "L_SHOULDER_ROLL", "L_SHOULDER_YAW", "L_ELBOW",
    "L_WRIST_ROLL", "L_WRIST_PITCH", "L_WRIST_YAW",
    "R_SHOULDER_PITCH", "R_SHOULDER_ROLL", "R_SHOULDER_YAW", "R_ELBOW",
    "R_WRIST_ROLL", "R_WRIST_PITCH", "R_WRIST_YAW",
]

_debug_done = False
_debug_sport_done = False


def _extract_sport(msg) -> dict:
    """Cherche tout champ qui ressemble à une info batterie sur
    SportModeState_ — imprime la liste complète une fois pour vérification
    manuelle (comme pour LowState_), plutôt que de supposer un nom précis.
    """
    global _debug_sport_done
    if not _debug_sport_done:
        print(f"[DEBUG champs SportModeState_ disponibles] {[f for f in dir(msg) if not f.startswith('_')]}",
              file=sys.stderr)
        _debug_sport_done = True

    result = {}
    candidates = ("bms", "bms_state", "battery", "battery_percent", "soc", "power_v")
    for attr in candidates:
        if hasattr(msg, attr):
            val = getattr(msg, attr)
            # val peut être un sous-message (bms) ou un nombre direct
            if hasattr(val, "soc"):
                result["battery_percent"] = float(val.soc)
            elif isinstance(val, (int, float)):
                result[attr] = float(val)
    return result


def _extract(msg) -> dict:
    global _debug_done
    if not _debug_done:
        # Une seule fois, pour t'aider à confirmer/corriger le nom du champ
        # batterie réel — regarde cette ligne dans les logs du serveur au
        # premier échantillon.
        print(f"[DEBUG champs LowState_ disponibles] {[f for f in dir(msg) if not f.startswith('_')]}",
              file=sys.stderr)
        _debug_done = True

    temps = {}
    try:
        for i, name in enumerate(JOINT_NAMES):
            t = msg.motor_state[i].temperature
            temps[name] = float(t[0] if isinstance(t, (list, tuple)) else t)
    except Exception as e:
        print(f"[erreur lecture temps] {e}", file=sys.stderr)

    result = {"joint_temps_c": temps}

    # Tension brute — champ documenté (voir doc Unitree "battery voltage").
    for attr in ("power_v",):
        if hasattr(msg, attr):
            result["power_v"] = float(getattr(msg, attr))
            break

    # Tentatives de pourcentage direct si le firmware l'expose (pas garanti
    # sur toutes les versions — d'où le try/except silencieux).
    for attr in ("bms_state", "bms"):
        if hasattr(msg, attr):
            bms = getattr(msg, attr)
            for pct_attr in ("soc", "battery_percent", "bat_percent"):
                if hasattr(bms, pct_attr):
                    result["battery_percent"] = float(getattr(bms, pct_attr))
                    break
            break

    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("interface", help="interface réseau vers le robot (ex: eth0)")
    ap.add_argument("--hz", type=float, default=2.0)
    args = ap.parse_args()

    ChannelFactoryInitialize(0, args.interface)
    latest = {}

    def _on_msg(msg):
        latest.update(_extract(msg))

    def _on_sport_msg(msg):
        latest.update(_extract_sport(msg))

    sub = ChannelSubscriber("rt/lowstate", LowState_)
    sub.Init(_on_msg, 10)

    if SportModeState_ is not None:
        try:
            sport_sub = ChannelSubscriber("rt/sportmodestate", SportModeState_)
            sport_sub.Init(_on_sport_msg, 10)
        except Exception as e:
            print(f"[rt/sportmodestate indisponible] {e}", file=sys.stderr)
    else:
        print("[SportModeState_ introuvable dans ce SDK — pas de tentative batterie via ce topic]",
              file=sys.stderr)

    period = 1.0 / args.hz
    while True:
        if latest:
            print(json.dumps(latest), flush=True)
        time.sleep(period)


if __name__ == "__main__":
    main()
