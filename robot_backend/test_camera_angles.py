"""
test_camera_angles.py — Génère 4 images fixes (une par preset de caméra),
en pose "stand", pour vérifier visuellement le cadrage AVANT de régénérer
des vidéos. Résultat à renvoyer à Claude pour inspection.

    /home/unitree/miniconda3/envs/lerobot/bin/python test_camera_angles.py
"""
import mujoco
from pathlib import Path
from PIL import Image

XML_PATH = str(Path(__file__).parent / "g1_model_rh56" / "g1_29dof_inspire_rh56.xml")
OUT_DIR = Path(__file__).parent / "camera_test"
OUT_DIR.mkdir(exist_ok=True)

CAMERA_PRESETS = {
    "face":          {"azimuth": 180, "elevation": -10, "distance": 2.2, "lookat": [0.0, 0.0, 0.9]},
    "trois_quarts":  {"azimuth": 225, "elevation": -15, "distance": 2.4, "lookat": [0.0, 0.0, 0.9]},
    "profil":        {"azimuth": 90, "elevation": -10, "distance": 2.2, "lookat": [0.0, 0.0, 0.9]},
    "dessus":        {"azimuth": 90, "elevation": -75, "distance": 1.8, "lookat": [0.0, 0.0, 0.7]},
}

model = mujoco.MjModel.from_xml_path(XML_PATH)
model.vis.global_.offwidth = 480
model.vis.global_.offheight = 640
data = mujoco.MjData(model)

key_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, "stand")
mujoco.mj_resetDataKeyframe(model, data, key_id)
mujoco.mj_forward(model, data)

renderer = mujoco.Renderer(model, height=640, width=480)

for name, p in CAMERA_PRESETS.items():
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.azimuth = p["azimuth"]
    cam.elevation = p["elevation"]
    cam.distance = p["distance"]
    cam.lookat[:] = p["lookat"]
    renderer.update_scene(data, camera=cam)
    img = renderer.render()
    out_path = OUT_DIR / f"preview_{name}.png"
    Image.fromarray(img).save(out_path)
    print(f"{name} -> {out_path}")

print("\nTermine. Recupere les 4 fichiers dans camera_test/ et envoie-les.")
