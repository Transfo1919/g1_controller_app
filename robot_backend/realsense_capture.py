"""
realsense_capture.py — Capture le flux couleur RealSense en continu et
l'écrit dans un fichier JPEG partagé (écriture atomique).

Existe car pyrealsense2 n'est compilé que pour Python 3.8/3.10 sur cette
machine, alors que notre backend FastAPI tourne en Python 3.13 (venv
g1_virtual_tablet) — incompatibilité binaire, pas juste une histoire de
pip install. On délègue donc la capture à un interpréteur qui a déjà
pyrealsense2 (système ou un env conda existant), et notre backend lit
juste le fichier JPEG résultant, sans jamais importer pyrealsense2.

    python3 realsense_capture.py
    # ou avec un env conda qui a pyrealsense2 :
    /home/unitree/miniconda3/envs/teleimager/bin/python realsense_capture.py
"""
import os
import sys
import time

import cv2
import numpy as np
import pyrealsense2 as rs

OUT_FILE = "/tmp/g1_realsense_latest.jpg"
FPS = 15


def main():
    ctx = rs.context()
    devices = ctx.query_devices()
    if len(devices) == 0:
        print("[realsense_capture] aucun device RealSense détecté")
        return 1
    serial = devices[0].get_info(rs.camera_info.serial_number)
    pipe = rs.pipeline()
    cfg = rs.config()
    cfg.enable_device(serial)
    cfg.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
    pipe.start(cfg)
    print(f"[realsense_capture] RealSense {serial} démarrée -> {OUT_FILE}")

    try:
        while True:
            try:
                frames = pipe.wait_for_frames(timeout_ms=5000)
                color = frames.get_color_frame()
                if not color:
                    continue
                frame = np.asanyarray(color.get_data())
                tmp = OUT_FILE + ".tmp"
                cv2.imwrite(tmp, frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                os.replace(tmp, OUT_FILE)  # écriture atomique
            except Exception as e:
                print(f"[realsense_capture] erreur : {e}")
                time.sleep(1)
                continue
            time.sleep(1 / FPS)
    finally:
        pipe.stop()


if __name__ == "__main__":
    sys.exit(main())
