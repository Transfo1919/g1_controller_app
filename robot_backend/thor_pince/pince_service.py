#!/usr/bin/env python3
"""Service HTTP des pinces, sur la Thor. L'Arduino est branche ici en USB.

    GET /pince/gauche          bascule la pince gauche   -> "G CLOSED" ou "G OPEN"
    GET /pince/droite          bascule la pince droite   -> "D CLOSED" ou "D OPEN"
    GET /pince/gauche/ouvrir   met la pince gauche ouverte -> "G OPEN"
    GET /pince/gauche/fermer   met la pince gauche fermee  -> "G CLOSED"   (idem droite)
    GET /pinces                etat connu des deux, sans bouger -> "G OPEN D UNKNOWN"
    GET /etat                  -> "ok <port>" si le port serie repond, sinon 503

ouvrir/fermer (app g1_controller) : le sketch ne connait que la bascule, donc le
service retient l'etat renvoye par chaque bascule (il est le seul a parler a la
carte). Etat connu et deja bon : rien ne bouge. Etat connu et different : une
bascule. Etat inconnu (service tout juste lance) : une bascule, et une seconde
si la reponse n'est pas l'etat voulu.

Le port serie est ouvert une seule fois et garde. L'UNO R4 ne redemarre pas a
l'ouverture du port, donc l'etat des pinces vit dans la carte.
Une bascule prend ~0,6 s : le sketch attend 500 ms avant de repondre.
"""
import glob
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial

PORT_HTTP = 8610
TOUCHE = {"gauche": "g", "droite": "d"}
LETTRE = {"gauche": "G", "droite": "D"}
_etat = {"gauche": None, "droite": None}   # "OPEN" / "CLOSED" / None = inconnu
_ser, _lock = None, threading.Lock()


def port_serie():
    p = sorted(glob.glob("/dev/serial/by-id/*Arduino*")) or sorted(glob.glob("/dev/ttyACM*"))
    if not p:
        raise FileNotFoundError("Arduino absent du bus USB")
    return p[0]


def basculer(main):
    global _ser
    with _lock:
        if _ser is None:
            _ser = serial.Serial(port_serie(), 115200, timeout=4, exclusive=True)
            # exclusive=True : seul proprietaire du port. Sans ca, deux programmes
            # peuvent l'ouvrir en meme temps et se voler les octets en silence.
            time.sleep(2.0)
            _ser.reset_input_buffer()
        try:
            _ser.write(TOUCHE[main].encode())
            _ser.flush()
            rep = _ser.readline().decode(errors="replace").strip()
        except Exception as e:
            _ser = None
            raise RuntimeError(f"erreur serie : {e}")
        if not rep:
            raise RuntimeError("pas de reponse de l'Arduino")
        mots = rep.split()
        if len(mots) == 2 and mots[0] == LETTRE[main] and mots[1] in ("OPEN", "CLOSED"):
            _etat[main] = mots[1]
        else:
            _etat[main] = None
        return rep


_lock_regler = threading.Lock()   # une seule commande ouvrir/fermer a la fois


def regler(main, fermer):
    voulu = "CLOSED" if fermer else "OPEN"
    with _lock_regler:
        if _etat[main] == voulu:
            return f"{LETTRE[main]} {voulu}"
        rep = basculer(main)
        if _etat[main] != voulu:      # etat de depart inconnu et mauvais sens : seconde bascule
            rep = basculer(main)
        return rep


def etats():
    return " ".join(f"{LETTRE[m]} {_etat[m] or 'UNKNOWN'}" for m in ("gauche", "droite"))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _repondre(self, code, texte):
        corps = texte.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        chemin = self.path.split("?")[0].rstrip("/")
        if chemin == "/etat":
            try:
                return self._repondre(200, f"ok {port_serie().split('/')[-1]}")
            except Exception as e:
                return self._repondre(503, str(e))
        if chemin == "/pinces":
            return self._repondre(200, etats())
        if chemin.startswith("/pince/"):
            parties = chemin[len("/pince/"):].split("/")
            main, action = parties[0], (parties[1] if len(parties) > 1 else None)
            if main not in TOUCHE:
                return self._repondre(404, "main inconnue : gauche ou droite")
            if action not in (None, "ouvrir", "fermer"):
                return self._repondre(404, "action inconnue : ouvrir ou fermer")
            try:
                rep = basculer(main) if action is None else regler(main, action == "fermer")
                return self._repondre(200, rep)
            except Exception as e:
                return self._repondre(503, str(e))
        self._repondre(404, "GET /pince/gauche | /pince/droite | /pince/<main>/ouvrir|fermer | /pinces | /etat")

    do_POST = do_GET


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT_HTTP
    print(f"pinces : http://192.168.123.166:{port}/pince/gauche", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
