"""
simple_camera.py — Flux caméra léger : UGREEN (UVC standard, OpenCV) et
RealSense D435i (couleur uniquement, pyrealsense2) — pas de YOLO, pas de
Flask séparé, tourne directement dans le process FastAPI.

Différent de vision/vision_server.py (qui reste disponible séparément
pour la détection YOLO/QR si besoin) — celui-ci sert juste à VOIR les
caméras, rien de plus.
"""
import os
import threading
import time
from typing import Optional

try:
    import cv2
    _CV2_ERROR: Optional[str] = None
except Exception as e:
    cv2 = None
    _CV2_ERROR = str(e)

UGREEN_DEVICE = os.environ.get("G1_UGREEN_DEVICE", "/dev/video0")

FPS = 20
IDLE_TIMEOUT_S = 15  # coupe la capture si plus personne ne regarde

_lock = threading.Lock()
_latest_frames: dict = {}       # "ugreen" | "realsense" -> bytes JPEG
_capture_threads: dict = {}
_stop_flags: dict = {}
_last_client_seen: dict = {}
_errors: dict = {}


def _encode(frame) -> Optional[bytes]:
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return buf.tobytes() if ok else None


def _touch(source: str):
    with _lock:
        _last_client_seen[source] = time.time()


def _idle(source: str) -> bool:
    with _lock:
        last_seen = _last_client_seen.get(source, 0)
    return time.time() - last_seen > IDLE_TIMEOUT_S


# ── UGREEN (UVC standard) ────────────────────────────────────────────────────

def _capture_ugreen_loop(stop_event: threading.Event):
    cap = cv2.VideoCapture(UGREEN_DEVICE)
    if not cap.isOpened():
        with _lock:
            _errors["ugreen"] = f"impossible d'ouvrir {UGREEN_DEVICE}"
        return
    try:
        while not stop_event.is_set():
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.1)
                continue
            jpg = _encode(frame)
            if jpg:
                with _lock:
                    _latest_frames["ugreen"] = jpg
                    _errors.pop("ugreen", None)
            if _idle("ugreen"):
                break
            time.sleep(1 / FPS)
    finally:
        cap.release()
        with _lock:
            _latest_frames.pop("ugreen", None)
            _capture_threads.pop("ugreen", None)


# ── RealSense D435i (couleur seulement) ──────────────────────────────────────
# pyrealsense2 n'est pas compatible avec le Python 3.13 de ce venv (voir
# realsense_capture.py) — on lit le fichier JPEG qu'un autre interpréteur
# écrit en continu, plutôt que d'accéder à la caméra directement ici.
REALSENSE_FILE = "/tmp/g1_realsense_latest.jpg"


def _capture_realsense_loop(stop_event: threading.Event):
    last_mtime = None
    while not stop_event.is_set():
        try:
            if os.path.exists(REALSENSE_FILE):
                mtime = os.path.getmtime(REALSENSE_FILE)
                if mtime != last_mtime:
                    with open(REALSENSE_FILE, "rb") as f:
                        jpg = f.read()
                    with _lock:
                        _latest_frames["realsense"] = jpg
                        _errors.pop("realsense", None)
                    last_mtime = mtime
            else:
                with _lock:
                    _errors["realsense"] = "realsense_capture.py ne tourne pas (fichier absent)"
        except Exception as e:
            with _lock:
                _errors["realsense"] = str(e)
        if _idle("realsense"):
            break
        time.sleep(1 / FPS)
    with _lock:
        _latest_frames.pop("realsense", None)
        _capture_threads.pop("realsense", None)


# ── API commune ───────────────────────────────────────────────────────────────

def _ensure_capturing(source: str):
    if source == "ugreen" and cv2 is None:
        raise RuntimeError(f"opencv indisponible : {_CV2_ERROR}")
    # Pas de vérification pyrealsense2 pour "realsense" : ce backend ne
    # l'importe jamais, il lit juste REALSENSE_FILE (voir plus haut).

    _touch(source)
    with _lock:
        existing = _capture_threads.get(source)
        if existing is not None and existing.is_alive():
            return
        stop_event = threading.Event()
        target = _capture_ugreen_loop if source == "ugreen" else _capture_realsense_loop
        t = threading.Thread(target=target, args=(stop_event,), daemon=True)
        _stop_flags[source] = stop_event
        _capture_threads[source] = t
        t.start()


def mjpeg_generator(source: str):
    """Générateur synchrone — exécuté dans un thread à part par
    Starlette/FastAPI pour un StreamingResponse, ne bloque pas le reste
    du serveur."""
    _ensure_capturing(source)
    boundary = b"--frame"
    waited = 0.0
    while True:
        _touch(source)
        with _lock:
            frame = _latest_frames.get(source)
            error = _errors.get(source)
        if frame is not None:
            waited = 0.0
            yield (boundary + b"\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n")
        elif error is not None:
            # Erreur définitive (device introuvable) : pas la peine de
            # continuer à essayer indéfiniment.
            return
        else:
            # Capture qui démarre — laisse quelques secondes avant d'abandonner.
            waited += 1 / FPS
            if waited > 5.0:
                return
        time.sleep(1 / FPS)


def status() -> dict:
    with _lock:
        return {
            "ugreen": {"available": cv2 is not None, "error": _errors.get("ugreen")},
            "realsense": {"available": os.path.exists(REALSENSE_FILE), "error": _errors.get("realsense")},
        }
