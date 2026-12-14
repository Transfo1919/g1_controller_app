"""
hand_worker.py — Thread de communication Modbus avec une main Inspire.

Partagé par hand_gui.py (tkinter) et hand_web.py (navigateur) : c'est le seul endroit
qui parle réellement aux mains, pour qu'il n'existe qu'une implémentation de la boucle
de lecture et du mode souple.

RÈGLE : le thread HandWorker est le SEUL autorisé à appeler hand_control.InspireHand.
Les interfaces lisent l'état via snapshot() et envoient des ordres via send() ; elles
ne touchent jamais au Modbus directement. Un socket Modbus n'est pas thread-safe et la
main n'accepte qu'un nombre limité de connexions simultanées.
"""

import time
import queue
import threading

import hand_control as hc

# ── Réglages ────────────────────────────────────────────────────────────────
POLL_HZ = 15.0                      # cadence lecture + suivi du mode souple
POS_MIN, POS_MAX = hc.POS_MIN, hc.POS_MAX

# Définies dans hand_control pour que appliquer_geste() et le mode souple de l'interface
# partagent exactement les mêmes réglages.
FORCE_SOUPLE, SPEED_SOUPLE = hc.FORCE_SOUPLE, hc.SPEED_SOUPLE
FORCE_RIGIDE, SPEED_RIGIDE = hc.FORCE_RIGIDE, hc.SPEED_RIGIDE

PRESETS = {
    "ouvert":  [0, 0, 0, 0, 0, 0],
    "fermé":   [2000, 2000, 2000, 2000, 2000, 2000],
    "pierre":  [1000, 1000, 1000, 1000, 800, 500],
    "feuille": [0, 0, 0, 0, 0, 500],
    "ciseaux": [1000, 1000, 0, 0, 800, 500],
}

SIDE_LABEL = {"right": "Droite", "left": "Gauche"}


class HandWorker(threading.Thread):
    """Thread propriétaire de la connexion Modbus. Seul autorisé à parler à la main."""

    def __init__(self, side):
        super().__init__(daemon=True)
        self.side = side
        self.hand = hc.InspireHand(side)
        self.cmds = queue.Queue()

        self._lock = threading.Lock()
        self._state = None          # dernier état lu
        self._error = None          # dernière erreur, affichée dans l'UI
        self._stop = threading.Event()

        self.teach = False
        self._recording = False
        self._frames = []
        self._t0 = 0.0
        # 2e étape d'un geste séquencé : (cible, échéance). Appliquée par la boucle,
        # jamais par un sleep dans _apply_commands — sinon la lecture d'état se fige
        # pendant 2 s et l'interface a l'air plantée.
        self._pending = None

    # — appelés depuis les threads d'interface —
    def snapshot(self):
        with self._lock:
            return self._state, self._error

    def send(self, kind, value=None):
        self.cmds.put((kind, value))

    def start_recording(self):
        with self._lock:
            self._frames = []
            self._t0 = time.time()
            self._recording = True

    def stop_recording(self):
        with self._lock:
            self._recording = False
            return list(self._frames)

    def frames(self):
        with self._lock:
            return list(self._frames)

    def n_frames(self):
        with self._lock:
            return len(self._frames)

    def is_recording(self):
        with self._lock:
            return self._recording

    def shutdown(self):
        self._stop.set()

    # — thread —
    def run(self):
        try:
            if not self.hand.connect():
                with self._lock:
                    self._error = f"connexion refusée ({self.hand.ip}:{hc.PORT})"
                return
        except Exception as e:
            with self._lock:
                self._error = f"connexion: {e}"
            return

        periode = 1.0 / POLL_HZ
        while not self._stop.is_set():
            t_frame = time.time()
            try:
                self._apply_commands()
                pos = self.hand.read_position()
                state = {
                    "position": pos,
                    "angle": self.hand.read_angle(),
                    "force": self.hand.read_force(),
                }
                # Mode souple : on réécrit en continu la position mesurée comme
                # consigne, donc la main suit le doigt au lieu de revenir en arrière.
                if self.teach:
                    # Une lecture aberrante (capteur non initialisé) ne doit pas être
                    # renvoyée en consigne ni faire planter la boucle : on saute le
                    # cycle de suivi et on le signale dans l'interface.
                    hors = hc.positions_hors_plage(pos)
                    if hors:
                        raise IOError("lecture aberrante sur " + ", ".join(
                            f"{hc.FINGER_NAMES[i]}={pos[i]}" for i in hors)
                            + " — bouge ce doigt une fois pour réinitialiser le capteur")
                    self.hand.set_positions(pos)
                elif self._pending and time.time() >= self._pending[1]:
                    self.hand.set_positions(self._pending[0])
                    self._pending = None

                with self._lock:
                    self._state = state
                    self._error = None
                    if self._recording:
                        # t0 recalé sur la 1re trame : start_recording() est appelé depuis
                        # un autre thread, potentiellement après la capture de t_frame,
                        # ce qui donnait un premier horodatage légèrement négatif.
                        if not self._frames:
                            self._t0 = t_frame
                        self._frames.append(dict(t=t_frame - self._t0, **state))
            except Exception as e:
                with self._lock:
                    self._error = str(e)

            reste = periode - (time.time() - t_frame)
            if reste > 0:
                time.sleep(reste)

        try:
            self.hand.disconnect()
        except Exception:
            pass

    def _apply_commands(self):
        """Vide la queue. La dernière consigne de position gagne (drag de curseur)."""
        while True:
            try:
                kind, value = self.cmds.get_nowait()
            except queue.Empty:
                return

            # Tout nouvel ordre annule une 2e étape en attente : sans ça, un coup de
            # curseur pendant les 2 s du séquençage serait écrasé par l'ancienne cible.
            self._pending = None

            if kind == "positions":
                # En mode souple la boucle de suivi écraserait la consigne : on
                # ignore, l'appelant doit sortir du mode souple d'abord.
                if not self.teach:
                    self.hand.set_positions(value)
            elif kind == "positions_seq":
                # Geste : pouce en retard pour fermer, en avance pour ouvrir.
                if not self.teach:
                    etape1, _sens = hc.sequencer(self.hand.read_position(), value)
                    self.hand.set_positions(etape1)
                    self._pending = (list(value), time.time() + hc.DELAI_SEQUENCE)
            elif kind == "teach":
                self.teach = bool(value)
                if self.teach:
                    self.hand.set_force([FORCE_SOUPLE] * 6)
                    self.hand.set_speed([SPEED_SOUPLE] * 6)
                else:
                    self.hand.set_force([FORCE_RIGIDE] * 6)
                    self.hand.set_speed([SPEED_RIGIDE] * 6)
                    self.hand.set_positions(self.hand.read_position())
            elif kind == "clear_errors":
                self.hand.clear_errors()


def demarrer_workers(sides, attente=1.0):
    """Démarre un worker par main et ne renvoie que ceux qui ont réussi à se connecter."""
    workers = [HandWorker(s) for s in sides]
    for w in workers:
        w.start()
    time.sleep(attente)      # laisse le temps de tenter la connexion

    vivants, morts = [], []
    for w in workers:
        _, err = w.snapshot()
        if err and not w.is_alive():
            morts.append((w.side, err))
        else:
            vivants.append(w)
    return vivants, morts
