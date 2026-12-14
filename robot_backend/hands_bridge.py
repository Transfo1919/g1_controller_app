"""
hands_bridge.py — Pont entre server.py (FastAPI, asyncio) et hand_control.py
(Modbus TCP synchrone, écrit par toi pour les mains Inspire RH56DFTP).

hand_control.py n'est PAS copié ici : on l'importe directement depuis
g1_motions_validated/mains/ (sys.path), pour ne jamais avoir deux versions
qui divergent. Toute la logique Modbus (mapping gauche/droite vérifié,
séquençage pouce/doigts, filtrage des lectures aberrantes après reset)
reste dans ce fichier, pas dupliquée ici.

⚠ Pas de lecture tactile : hand_control.py ne l'implémente pas (aucun
registre tactile lu dans le fichier, vérifié). Le champ `tactile` renvoyé
ici est donc toujours vide — à ajouter plus tard si vous identifiez les
bons registres, pas inventé pour l'instant.
"""
import os
import sys
import threading
import time
from typing import Optional

MAINS_DIR = os.environ.get("G1_MAINS_DIR", "/home/unitree/g1_motions_validated/mains")
sys.path.insert(0, MAINS_DIR)

try:
    import hand_control as hc
    _IMPORT_ERROR = None
except Exception as e:  # pragma: no cover
    hc = None
    _IMPORT_ERROR = str(e)

# Ordre hand_control.py (FINGER_NAMES) -> ordre attendu par l'app Flutter
# (HandDof: pouceRotation, pouceFlexion, indexFinger, majeur, annulaire, auriculaire)
_HAND_CONTROL_ORDER = ["pinky", "ring", "middle", "index", "thumb_bend", "thumb_rot"]
_APP_ORDER = ["auriculaire", "annulaire", "majeur", "indexFinger", "pouceFlexion", "pouceRotation"]
# Index dans hand_control.py pour chaque position de _APP_ORDER
_REORDER = [_HAND_CONTROL_ORDER.index(
    {"auriculaire": "pinky", "annulaire": "ring", "majeur": "middle",
     "indexFinger": "index", "pouceFlexion": "thumb_bend", "pouceRotation": "thumb_rot"}[name]
) for name in _APP_ORDER]

_lock = threading.Lock()
_state = {"left": None, "right": None, "error": _IMPORT_ERROR}
_gesture_lock = threading.Lock()  # une seule commande de geste à la fois


def _read_current(hand) -> list:
    """hand_control.py définit REG_CURRENT mais n'a pas de read_current() —
    on l'ajoute ici via la méthode _read() déjà existante (même registre,
    6 valeurs, documenté dans l'en-tête de hand_control.py)."""
    try:
        return hand._read(hc.REG_CURRENT, 6)
    except Exception:
        return [0] * 6


def _reorder(values: list) -> list:
    return [values[i] for i in _REORDER]


def _poll_loop(hz: float = 2.0):
    if hc is None:
        return
    hand_r = hc.InspireHand("right")
    hand_l = hc.InspireHand("left")
    ok_r = hand_r.connect()
    ok_l = hand_l.connect()
    if not ok_r or not ok_l:
        with _lock:
            _state["error"] = f"connexion mains échouée (right={ok_r}, left={ok_l})"
        return

    period = 1.0 / hz
    while True:
        try:
            for side, hand in (("right", hand_r), ("left", hand_l)):
                pos = hand.read_position()
                if hc.positions_hors_plage(pos):
                    # Lecture aberrante (main juste redémarrée, DOF jamais
                    # commandé) — on garde le dernier état valide plutôt que
                    # d'exposer une valeur connue fausse.
                    continue
                angle = hand.read_angle()
                force = hand.read_force()
                temp = hand.read_temperature()
                errors = hand.read_errors()
                current = _read_current(hand)

                actuators = []
                for i, dof_name in enumerate(_APP_ORDER):
                    idx = _REORDER[i]
                    actuators.append({
                        "dof": dof_name,
                        "angle_deg": float(angle[idx]),  # échelle 0-1000 (1000=ouvert), pas des degrés réels
                        "force_n": float(force[idx]) / 1000.0 * 9.81,  # grammes -> newtons (approx.)
                        "current_ma": float(current[idx]),
                        "temp_c": float(temp[idx]),
                        "error_code": int(errors[idx]),
                    })

                with _lock:
                    _state[side] = {"actuators": actuators, "tactile": []}
                    _state["error"] = None
        except Exception as e:
            with _lock:
                _state["error"] = str(e)
        time.sleep(period)


def start():
    """À appeler une fois au démarrage du serveur FastAPI."""
    if hc is None:
        print(f"[hands_bridge] hand_control.py introuvable ou erreur d'import : {_IMPORT_ERROR}")
        return
    t = threading.Thread(target=_poll_loop, daemon=True)
    t.start()


def get_state() -> dict:
    with _lock:
        return {"left": _state["left"], "right": _state["right"], "error": _state["error"]}


def apply_gesture(name: str, side: Optional[str] = None) -> dict:
    """Appelle hand_control.appliquer_geste() dans un thread séparé
    (bloquant, ~4s avec le séquençage pouce/doigts) — à utiliser via
    loop.run_in_executor côté server.py pour ne pas geler l'event loop.

    side=None : les deux mains (comportement d'origine de appliquer_geste).
    side="left"/"right" : une seule main — réutilise sequencer()/InspireHand/
    FORCE_RIGIDE/SPEED_RIGIDE de hand_control.py, pas de logique dupliquée,
    car appliquer_geste() elle-même ne prend pas de paramètre de côté.
    """
    if hc is None:
        return {"status": "erreur", "detail": _IMPORT_ERROR}
    if not _gesture_lock.acquire(blocking=False):
        return {"status": "refusé", "detail": "un geste des mains est déjà en cours"}
    try:
        if side is None:
            hc.appliquer_geste(name)
            return {"status": "terminé", "gesture": name, "side": "both"}

        gestes = hc.charger_gestes()
        if name not in gestes:
            return {"status": "erreur", "detail": f"geste inconnu: {name}"}
        if side not in gestes[name]:
            return {"status": "erreur", "detail": f"pas de pose '{side}' enregistrée pour {name}"}

        cible = gestes[name][side]
        hand = hc.InspireHand(side)
        if not hand.connect():
            return {"status": "erreur", "detail": f"connexion impossible à la main {side}"}
        try:
            hand.set_force([hc.FORCE_RIGIDE] * 6)
            hand.set_speed([hc.SPEED_RIGIDE] * 6)
            etape1, _sens = hc.sequencer(hand.read_position(), cible)
            hand.set_positions(etape1)
            time.sleep(2.0)  # même délai par défaut que appliquer_geste()
            hand.set_positions(cible)
        finally:
            hand.disconnect()
        return {"status": "terminé", "gesture": name, "side": side}
    except Exception as e:
        return {"status": "erreur", "detail": str(e)}
    finally:
        _gesture_lock.release()
