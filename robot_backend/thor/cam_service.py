#!/usr/bin/env python3
"""Service caméras de la Thor pour l'app G1 controller (port 8620).

Toutes les caméras du robot sont branchées sur la Thor. Ce service les diffuse
en MJPEG, et le serveur de l'app sur l'Orin (server.py, /camera/...) le relaie
vers le téléphone.

    GET /cameras        -> [{"nom", "libelle", "branchee", "active"}]
    GET /flux/<nom>     -> flux MJPEG (multipart/x-mixed-replace)

Les caméras sont appelées par leur nom fixe (~/cameras/<nom>, voir ~/CAMERAS.md),
jamais par /dev/videoN. Une caméra n'est ouverte que pendant qu'on la regarde, et
une seule à la fois : les HBVCAM partagent un lien USB 2.0, et une caméra déjà
prise par un autre programme (face_id, g1-visage) ne s'ouvre pas une seconde fois.
Dans ce cas le flux montre une image qui le dit, au lieu de rester noir.

Lancé par le service utilisateur g1-cam-app (voir g1-cam-app.service).
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

PORT = 8620
DOSSIER = os.path.expanduser("~/cameras")
CAMERAS = {
    "ugreen": "Tête (table)",
    "realsense": "RealSense",
    "nez": "Nez",
    "main_gauche": "Main gauche",
    "main_droite": "Main droite",
}
TAILLE = (640, 480)
FPS = 15
QUALITE = 70


def peripherique(nom):
    """/dev/videoN derrière ~/cameras/<nom>, ou None si la caméra n'est pas branchée."""
    cible = os.path.realpath(os.path.join(DOSSIER, nom))
    return cible if cible.startswith("/dev/video") and os.path.exists(cible) else None


def image_message(texte, sous=""):
    # cv2.putText ne connaît pas les accents : messages en ASCII.
    img = np.full((TAILLE[1], TAILLE[0], 3), 28, np.uint8)
    cv2.putText(img, texte, (24, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (90, 90, 240), 2)
    if sous:
        cv2.putText(img, sous, (24, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (170, 170, 170), 1)
    return cv2.imencode(".jpg", img)[1].tobytes()


class Flux:
    """Une capture partagée par ses clients, fermée quand le dernier s'en va."""

    actifs, lock = {}, threading.Lock()

    @classmethod
    def prendre(cls, nom):
        with cls.lock:
            # Une seule caméra à la fois : regarder une autre caméra coupe la précédente.
            for autre, f in list(cls.actifs.items()):
                if autre != nom:
                    f.stop = True
                    cls.actifs.pop(autre)
            f = cls.actifs.get(nom)
            if f is None:
                f = cls.actifs[nom] = cls(nom)
            f.clients += 1
            return f

    @classmethod
    def rendre(cls, f):
        with cls.lock:
            f.clients -= 1
            if f.clients <= 0:
                f.stop = True
                if cls.actifs.get(f.nom) is f:
                    cls.actifs.pop(f.nom)

    def __init__(self, nom):
        self.nom, self.clients, self.stop = nom, 0, False
        self.jpeg, self.t_image, self.erreur = None, 0.0, None
        threading.Thread(target=self._boucle, daemon=True).start()

    def _ouvrir(self):
        dev = peripherique(self.nom)
        if dev is None:
            self.erreur = ("camera non branchee", f"~/cameras/{self.nom}")
            return None
        cap = cv2.VideoCapture(dev, cv2.CAP_V4L2)
        if not cap.isOpened():
            self.erreur = ("camera deja utilisee ?", dev)
            return None
        if self.nom != "realsense":
            # MJPG : les HBVCAM tiennent ensemble sur le lien USB 2.0, pas en YUYV.
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, TAILLE[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, TAILLE[1])
        cap.set(cv2.CAP_PROP_FPS, FPS)
        return cap

    def _boucle(self):
        cap, echecs, t_lumiere = self._ouvrir(), 0, time.time()
        while not self.stop:
            if cap is None:
                time.sleep(2)
                cap = self._ouvrir()
                continue
            ok, img = cap.read()
            if not ok:
                # Une caméra prise ailleurs s'ouvre parfois mais ne livre rien.
                echecs += 1
                if echecs >= 15:
                    self.erreur = ("camera muette (deja utilisee ?)", self.nom)
                    cap.release()
                    cap, echecs = self._ouvrir(), 0
                time.sleep(0.1)
                continue
            echecs = 0
            # L'UGREEN finit parfois par ne livrer que du noir : on la rouvre.
            if img[::8, ::8].mean() < 2.0:
                if time.time() - t_lumiere > 4:
                    cap.release()
                    cap, t_lumiere = self._ouvrir(), time.time()
                    continue
            else:
                t_lumiere = time.time()
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, QUALITE])
            if ok:
                self.jpeg, self.t_image, self.erreur = buf.tobytes(), time.time(), None
        if cap is not None:
            cap.release()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, code, data):
        corps = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        chemin = self.path.split("?")[0].rstrip("/")
        if chemin == "/cameras":
            return self._json(200, [
                {"nom": n, "libelle": l, "branchee": peripherique(n) is not None,
                 "active": n in Flux.actifs}
                for n, l in CAMERAS.items()])
        if chemin.startswith("/flux/"):
            nom = chemin[len("/flux/"):]
            if nom not in CAMERAS:
                return self._json(404, {"detail": f"camera inconnue, attendu : {list(CAMERAS)}"})
            return self._flux(nom)
        self._json(404, {"detail": "GET /cameras | /flux/<nom>"})

    def _flux(self, nom):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        f = Flux.prendre(nom)
        derniere, t_message = 0.0, 0.0
        try:
            while not f.stop:
                jpeg = None
                if f.t_image > derniere:
                    jpeg, derniere = f.jpeg, f.t_image
                elif f.erreur and time.time() - t_message > 1:
                    jpeg, t_message = image_message(*f.erreur), time.time()
                if jpeg:
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                    self.wfile.flush()
                time.sleep(1 / (2 * FPS))
        except OSError:
            pass  # client parti
        finally:
            Flux.rendre(f)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    print(f"cameras : http://0.0.0.0:{port}/cameras", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
