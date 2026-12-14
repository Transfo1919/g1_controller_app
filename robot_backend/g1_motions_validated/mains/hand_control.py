"""
inspire_hand.py — Contrôle et enregistrement des mains Inspire RH56DFTP via Modbus TCP

Basé sur : THE DEXTEROUS HAND RH56DFTP USER MANUAL, V1.0.0 (Beijing Inspire-Robots)
Registres et plages vérifiés contre la doc officielle (voir section 2.6).

CONNEXION (config Unitree G1) — mapping vérifié physiquement le 2026-08-05 :
    Main droite : 192.168.123.211:6000
    Main gauche : 192.168.123.210:6000
    device_id (unit) = 1
    (Attention : plusieurs exemples du SDK constructeur annoncent l'inverse. Voir HAND_IPS.)

ORDRE DES 6 DOF (constant pour tous les registres groupés) :
    [0] petit doigt (little finger / pinky)
    [1] annulaire   (ring finger)
    [2] majeur      (middle finger)
    [3] index       (index finger)
    [4] pouce - flexion (thumb bending)
    [5] pouce - rotation (thumb rotation)

REGISTRES CLÉS (adresse = word address, lecture via function code 03) :
    POS_SET    1474   écriture   0-2000   0=ouvert max, 2000=fermé max
    ANGLE_SET  1486   écriture   0-1000 ou -1 (pas d'action)
    FORCE_SET  1498   écriture   0-3000   seuil de force (g)
    SPEED_SET  1522   écriture   0-1000
    POS_ACT    1534   lecture    0-2000
    ANGLE_ACT  1546   lecture    0-1000
    FORCE_ACT  1582   lecture    -4000 à 4000 (g)
    CURRENT    1594   lecture    0-2000 (mA)
    ERROR      1606   lecture    6 octets, un par DOF (bitfield) -> count=3, PAS 6
    TEMP       1618   lecture    6 octets, un par DOF (°C)       -> count=3, PAS 6

Chaque registre "6 short" occupe 6 registres Modbus de 16 bits (12 octets), lus/écrits
en un seul appel read_holding_registers(adresse, count=6) / write_registers(adresse, [...]).
ATTENTION : ERROR et TEMP sont des champs "6 octets" et non "6 short" — ils tiennent dans
3 registres (2 octets utiles par registre). Le SDK constructeur les lit bien en count=3
(inspire_sdkpy/inspire_sdk.py:55-57). Les lire en count=6 déborde sur le registre suivant.

SENS DES ANGLES (déterminé empiriquement le 2026-08-05, non documenté dans le manuel) :
    ANGLE_ACT est l'INVERSE de POS_ACT -> 1000 = ouvert, 0 = fermé.
    Mesuré sur les deux mains, 12 échantillons concordants (ex. pos 274 <-> angle 987,
    pos 1004 <-> angle 520). Relation monotone décroissante, non exactement linéaire.
"""

import os
import json
import time
import pickle
import inspect
import logging
from typing import List
from pymodbus.client import ModbusTcpClient

log = logging.getLogger(__name__)

# Protocole 4 et pas le défaut (5 sous python3.13) : les logs doivent rester lisibles
# depuis python3.8 (chaîne G1) et depuis l'env conda lerobot. Le protocole 4 passe partout.
PICKLE_PROTOCOL = 4

# pymodbus a renommé le kwarg d'adresse d'esclave `slave` -> `device_id` en 3.9, et l'a
# rendu keyword-only. Cette machine a les deux versions : python3 = pymodbus 3.13
# (device_id), python3.8 = pymodbus 3.6.9 (slave). On détecte au lieu de coder en dur,
# sinon le script ne tourne que sous un seul interpréteur.
_UNIT_KW = (
    "device_id"
    if "device_id" in inspect.signature(ModbusTcpClient.read_holding_registers).parameters
    else "slave"
)

# ── Connexion ────────────────────────────────────────────────────────────
# MAPPING GAUCHE/DROITE — VÉRIFIÉ PHYSIQUEMENT le 2026-08-05 sur le robot.
# Les exemples du SDK constructeur se contredisent ; ce sont les drivers DOUBLE main
# qui ont raison, les drivers mono-main sont faux :
#     ✅ Headless_driver_double.py / Vision_driver_double.py (右手/左手) -> r=.211, l=.210
#     ❌ Headless_driver_r.py / Vision_driver.py / Headless_driver_l.py -> r=.210, l=.211
# Aucun registre ne distingue les deux mains (blocs de config 1000-1059 identiques bit à
# bit) : seule l'observation physique tranche. `python3 hand_control.py --identify` permet
# de refaire le test si un doute revient (ex. après recâblage).
HAND_IPS = {
    "right": "192.168.123.211",
    "left": "192.168.123.210",
}
PORT = 6000
DEVICE_ID = 1

# ── Registres (adresses officielles, confirmées manuel V1.0.0) ────────────
REG_POS_SET = 1474
REG_ANGLE_SET = 1486
REG_FORCE_SET = 1498
REG_SPEED_SET = 1522
REG_POS_ACT = 1534
REG_ANGLE_ACT = 1546
REG_FORCE_ACT = 1582
REG_CURRENT = 1594
REG_ERROR = 1606
REG_TEMP = 1618
REG_CLEAR_ERROR = 1004

FINGER_NAMES = ["pinky", "ring", "middle", "index", "thumb_bend", "thumb_rot"]

POS_MIN, POS_MAX = 0, 2000


def positions_hors_plage(positions: List[int]) -> List[int]:
    """Indices des DOF hors 0-2000.

    Après un redémarrage de la main, POS_ACT d'un DOF jamais commandé peut renvoyer
    une valeur non initialisée (constaté le 2026-08-05 : auriculaire droit figé à 7931,
    registre d'erreur à 0, POS_SET à sa valeur par défaut 500). La valeur redevient
    correcte dès que l'actionneur est commandé une fois. À filtrer avant de transformer
    une lecture en consigne, sinon on réécrit la valeur aberrante.
    """
    return [i for i, v in enumerate(positions) if not POS_MIN <= v <= POS_MAX]

# Force/vitesse par doigt. « Souple » sert au mode teach (la main cède sous le doigt),
# « rigide » à atteindre et tenir un état. Valeurs reprises de hand_teach.py.
FORCE_SOUPLE, SPEED_SOUPLE = 200, 60
FORCE_RIGIDE, SPEED_RIGIDE = 1000, 500

# Résolu à côté du module, pas dans le répertoire courant : le fichier de gestes suit
# le code quel que soit l'endroit d'où on lance les scripts.
FICHIER_GESTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gestes_mains.pkl")

# Décalage doigts/pouce par défaut. 2 s : mesuré suffisant pour que les doigts soient
# repliés avant que le pouce se pose (SPEED_RIGIDE=500).
DELAI_SEQUENCE = 2.0


def sauvegarder(chemin: str, data: dict):
    """Écrit `data` en pickle ou en JSON selon l'extension du chemin (.json -> JSON)."""
    if chemin.lower().endswith(".json"):
        with open(chemin, "w") as f:
            json.dump(data, f, indent=2)
    else:
        with open(chemin, "wb") as f:
            pickle.dump(data, f, protocol=PICKLE_PROTOCOL)


def charger(chemin: str) -> dict:
    """Relit un log écrit par sauvegarder(), quel que soit son format."""
    if chemin.lower().endswith(".json"):
        with open(chemin) as f:
            return json.load(f)
    with open(chemin, "rb") as f:
        return pickle.load(f)


def charger_gestes(chemin: str = FICHIER_GESTES) -> dict:
    """Renvoie {nom: {'right': [6], 'left': [6]}} depuis un fichier de gestes."""
    return charger(chemin).get("gestes") or {}


IDX_DOIGTS = (0, 1, 2, 3)      # pinky, ring, middle, index
IDX_POUCE = (4, 5)             # thumb_bend, thumb_rot


def sequencer(courant: List[int], cible: List[int]):
    """Découpe un mouvement en 2 étapes pour éviter la collision pouce/doigts.

    Le pouce et les doigts se disputent le même volume au-dessus de la paume :
    envoyer les 6 consignes d'un coup fait buter l'index et le pouce l'un contre
    l'autre (constaté le 2026-08-05 : index bloqué à 1257 pour une cible à 1900,
    à 566 g de poussée).

    Sens déduit du déplacement moyen des 4 doigts :
      • fermeture -> doigts d'abord, pouce EN RETARD (il se pose par-dessus)
      • ouverture -> pouce d'abord, doigts EN RETARD (il dégage le passage)

    Renvoie (etape1, sens). L'étape 2 est toujours la cible complète.
    """
    moy = lambda v, idx: sum(v[i] for i in idx) / len(idx)
    ferme = moy(cible, IDX_DOIGTS) > moy(courant, IDX_DOIGTS)

    etape1 = list(courant)
    for i in (IDX_DOIGTS if ferme else IDX_POUCE):
        etape1[i] = cible[i]
    return etape1, ("fermeture" if ferme else "ouverture")


def appliquer_geste(nom: str, chemin: str = FICHIER_GESTES, delai: float = 2.0,
                    attendre: float = 0.0) -> dict:
    """Amène les mains à l'état enregistré sous `nom`, pouce séquencé.

    `delai` : décalage en secondes entre les doigts et le pouce (0 = tout d'un coup,
    comportement d'origine). Le SENS du décalage est choisi automatiquement par
    sequencer() — pouce en retard pour fermer, en avance pour ouvrir.

    Force et vitesse sont remises en rigide : si la main a servi en mode souple, elle
    n'aurait pas assez de couple pour atteindre l'état.

    Les deux mains avancent en parallèle (étape 1 sur les deux, puis étape 2), pour ne
    pas cumuler les délais.
    """
    gestes = charger_gestes(chemin)
    if nom not in gestes:
        raise KeyError(f"geste inconnu: {nom} (dispo: {', '.join(sorted(gestes))})")

    mains = {}
    try:
        for side, cible in gestes[nom].items():
            hand = InspireHand(side)
            if not hand.connect():
                raise ConnectionError(f"connexion impossible à la main {side} ({hand.ip})")
            hand.set_force([FORCE_RIGIDE] * 6)
            hand.set_speed([SPEED_RIGIDE] * 6)
            mains[side] = (hand, list(cible))

        infos = {}
        if delai > 0:
            for side, (hand, cible) in mains.items():
                etape1, sens = sequencer(hand.read_position(), cible)
                hand.set_positions(etape1)
                infos[side] = {"sens": sens, "etape1": etape1, "cible": cible}
            time.sleep(delai)

        for side, (hand, cible) in mains.items():
            hand.set_positions(cible)
            infos.setdefault(side, {"sens": "direct", "cible": cible})

        if attendre:
            time.sleep(attendre)
        return infos
    finally:
        for hand, _ in mains.values():
            hand.disconnect()


def _unpack_bytes(registers: List[int]) -> List[int]:
    """3 registres 16 bits -> 6 octets, octet de poids fort d'abord.

    Ordre repris tel quel du SDK constructeur (inspire_sdk.py:176-184) pour rester
    cohérent avec les topics DDS publiés par Headless_driver_double.py.
    """
    out = []
    for reg in registers:
        out.append((reg >> 8) & 0xFF)
        out.append(reg & 0xFF)
    return out


class InspireHand:
    """Contrôle et lecture d'une main Inspire RH56DFTP via Modbus TCP."""

    def __init__(self, side: str):
        if side not in HAND_IPS:
            raise ValueError(f"side doit être 'left' ou 'right', reçu: {side}")
        self.side = side
        self.ip = HAND_IPS[side]
        self.client = ModbusTcpClient(self.ip, port=PORT)

    def connect(self) -> bool:
        ok = self.client.connect()
        if not ok:
            log.error(f"Connexion échouée à la main {self.side} ({self.ip}:{PORT})")
        return ok

    def disconnect(self):
        self.client.close()

    # ── Helpers Modbus (gèrent le kwarg d'unité et les réponses d'erreur) ─
    def _read(self, address: int, count: int) -> List[int]:
        result = self.client.read_holding_registers(
            address, count=count, **{_UNIT_KW: DEVICE_ID}
        )
        # Une réponse Modbus en erreur n'a PAS d'attribut .registers : sans ce garde-fou
        # on part en AttributeError opaque au milieu d'une boucle d'enregistrement.
        if result.isError():
            raise IOError(f"[{self.side}] lecture Modbus @{address} échouée: {result}")
        return list(result.registers)

    def _write(self, address: int, values: List[int]):
        result = self.client.write_registers(address, values, **{_UNIT_KW: DEVICE_ID})
        if result.isError():
            raise IOError(f"[{self.side}] écriture Modbus @{address} échouée: {result}")

    # ── Écriture ────────────────────────────────────────────────────────
    def set_angles(self, angles: List[int]):
        """angles: liste de 6 valeurs, 0-1000 ou -1 (pas d'action) par doigt.

        1000 = ouvert, 0 = fermé (inverse de set_positions).
        """
        assert len(angles) == 6, "attendu 6 valeurs (une par DOF)"
        self._write(REG_ANGLE_SET, angles)

    def set_positions(self, positions: List[int]):
        """positions: liste de 6 valeurs, 0-2000 par doigt (0=ouvert, 2000=fermé)."""
        assert len(positions) == 6
        # Refus explicite plutôt que clamp silencieux : une valeur hors plage vient
        # presque toujours d'un POS_ACT non initialisé recopié en consigne.
        hors = positions_hors_plage(positions)
        if hors:
            details = ", ".join(f"{FINGER_NAMES[i]}={positions[i]}" for i in hors)
            raise ValueError(f"[{self.side}] position hors plage 0-2000 : {details}")
        self._write(REG_POS_SET, positions)

    def set_force(self, forces: List[int]):
        """Seuil de force par doigt, 0-3000 (g). Bas = main souple (mode teach)."""
        assert len(forces) == 6
        self._write(REG_FORCE_SET, forces)

    def set_speed(self, speeds: List[int]):
        """Vitesse par doigt, 0-1000."""
        assert len(speeds) == 6
        self._write(REG_SPEED_SET, speeds)

    def open_hand(self):
        # POS_SET : sens confirmé par le manuel (0 = ouverture max, 2000 = fermeture max)
        self.set_positions([0, 0, 0, 0, 0, 0])

    def close_hand(self):
        self.set_positions([2000, 2000, 2000, 2000, 2000, 2000])

    def clear_errors(self):
        # FC6 (write_register, valeur unique) comme le SDK constructeur, pas FC16.
        self.client.write_register(REG_CLEAR_ERROR, 1, **{_UNIT_KW: DEVICE_ID})

    # ── Lecture ─────────────────────────────────────────────────────────
    def read_position(self) -> List[int]:
        """Position actuelle des actionneurs, 0-2000, 6 valeurs (0=ouvert, 2000=fermé)."""
        return self._read(REG_POS_ACT, 6)

    def read_angle(self) -> List[int]:
        """Angle actuel de chaque DOF, 0-1000, 6 valeurs (1000=ouvert, 0=fermé)."""
        return self._read(REG_ANGLE_ACT, 6)

    def read_force(self) -> List[int]:
        """Force actuelle appliquée par chaque doigt, en grammes (signé), 6 valeurs."""
        # Les valeurs sont signées (-4000 à 4000) : conversion depuis unsigned 16-bit si besoin
        return [v - 65536 if v > 32767 else v for v in self._read(REG_FORCE_ACT, 6)]

    def read_errors(self) -> List[int]:
        """Code d'erreur par DOF (bitfield). 6 octets packés dans 3 registres."""
        return _unpack_bytes(self._read(REG_ERROR, 3))

    def read_temperature(self) -> List[int]:
        """Température par DOF en °C. 6 octets packés dans 3 registres."""
        return _unpack_bytes(self._read(REG_TEMP, 3))

    def read_full_state(self) -> dict:
        """État complet en un seul appel logique (4 lectures groupées)."""
        return {
            "position": self.read_position(),
            "angle": self.read_angle(),
            "force": self.read_force(),
        }


# ── Enregistrement ──────────────────────────────────────────────────────
def enregistrer_etat_mains(
    duree_s: float = 10.0,
    freq_hz: float = 20.0,
    fichier_sortie: str = "log_mains.pkl",
    inclure_force: bool = True,
):
    """Enregistre l'état des deux mains à intervalle régulier.

    Le format suit l'extension de `fichier_sortie` : .pkl (défaut) ou .json.
    """
    hand_r = InspireHand("right")
    hand_l = InspireHand("left")

    # Connexion des deux mains avant toute chose : si la seconde échoue, on ferme la
    # première au lieu de laisser un socket ouvert derrière l'exception.
    ok_r = hand_r.connect()
    ok_l = hand_l.connect()
    if not (ok_r and ok_l):
        hand_r.disconnect()
        hand_l.disconnect()
        rates = [s for s, ok in (("right", ok_r), ("left", ok_l)) if not ok]
        raise ConnectionError(f"Connexion impossible à la/les main(s): {', '.join(rates)}")

    log_data = []
    t0 = time.time()
    periode = 1.0 / freq_hz

    try:
        while time.time() - t0 < duree_s:
            t_frame = time.time()
            frame = {
                "t": t_frame - t0,
                "right": {
                    "angle": hand_r.read_angle(),
                },
                "left": {
                    "angle": hand_l.read_angle(),
                },
            }
            if inclure_force:
                frame["right"]["force"] = hand_r.read_force()
                frame["left"]["force"] = hand_l.read_force()

            log_data.append(frame)

            # cadence régulière, en tenant compte du temps déjà consommé par les lectures
            elapsed = time.time() - t_frame
            if elapsed < periode:
                time.sleep(periode - elapsed)
    finally:
        hand_r.disconnect()
        hand_l.disconnect()

    sauvegarder(
        fichier_sortie,
        {
            "fps": freq_hz,
            "finger_order": FINGER_NAMES,
            "angle_range": "0-1000, 1000=ouvert 0=fermé (déterminé empiriquement par corrélation avec POS_ACT, 2026-08-05)",
            "hand_ip_mapping": dict(HAND_IPS),
            "hand_ip_mapping_verified": True,  # vérifié physiquement 2026-08-05
            "force_range": "-4000 à 4000 grammes",
            "frames": log_data,
        },
    )
    fmt = "JSON" if fichier_sortie.lower().endswith(".json") else "pickle"
    print(f"Enregistré {len(log_data)} frames dans {fichier_sortie} ({fmt})")
    return log_data


def identifier_mains():
    """Bouge le pouce d'UNE seule main (celle déclarée 'right') pour vérifier le mapping L/R.

    Les exemples du SDK constructeur se contredisent sur .210 vs .211 et aucun registre ne
    distingue les deux mains : seule l'observation physique tranche.
    """
    hand = InspireHand("right")
    if not hand.connect():
        raise ConnectionError(f"Connexion impossible à {hand.ip}")

    try:
        avant = hand.read_angle()
        print(f"Main déclarée 'right' -> {hand.ip}")
        print(f"  angles avant : {avant}")
        input("  Le pouce de cette main va bouger. Regarde le robot, puis [Entrée]...")

        # -1 = "pas d'action" sur les 5 autres DOF : seul le pouce bouge.
        hand.set_angles([-1, -1, -1, -1, 300, -1])
        time.sleep(1.5)
        hand.set_angles([-1, -1, -1, -1, avant[4], -1])
        time.sleep(1.0)

        rep = input("  Quelle main a bougé ? [d]roite / [g]auche : ").strip().lower()
        if rep.startswith("d"):
            print(f"  ✅ Mapping correct : right={HAND_IPS['right']}, left={HAND_IPS['left']}")
        elif rep.startswith("g"):
            print(f"  ❌ Mapping INVERSÉ. Corriger HAND_IPS en :")
            print(f"       right: {HAND_IPS['left']}\n       left:  {HAND_IPS['right']}")
        else:
            print("  Réponse non reconnue, rien conclu.")
    finally:
        hand.disconnect()


if __name__ == "__main__":
    import sys

    if "--identify" in sys.argv:
        identifier_mains()
    else:
        # Exemple : enregistrer 10 secondes à 20 Hz. Pour bouger les doigts à la main
        # pendant l'enregistrement, il faut le mode souple (hand_gui.py ou hand_teach.py) :
        # sans lui les actionneurs tiennent leur consigne et résistent.
        enregistrer_etat_mains(duree_s=10.0, freq_hz=20.0, fichier_sortie="log_mains.pkl")