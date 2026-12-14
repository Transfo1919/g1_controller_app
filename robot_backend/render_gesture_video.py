"""
render_gesture_video.py — Génère une vidéo MuJoCo d'un geste .pkl.

Ne pilote QUE les bras dans le rendu, jamais les jambes ni la taille — exactement
comme play_motion.py sur le robot réel (sport mode gardé, jambes toujours
laissées au contrôleur d'équilibre embarqué). Un rendu qui ferait bouger
les jambes mentirait sur ce qui va vraiment se passer sur le G1.

Modèle : g1_mocap_29dof_with_hands.xml (dépôt officiel Unitree G1
Description, pas celui d'unitree_lerobot utilisé au tout début) — même
structure/ordre de joints (vérifié par découverte réelle), MAIS avec un
vrai keyframe de pose debout nommé "stand" (qpos root z=0.79, coudes
fléchis à 1.28 rad) — contrairement à la version précédente où on
cherchait un keyframe "home" qui n'existait pas, on partait donc de
qpos=0 (pose potentiellement improbable).

Mapping .pkl (dof_pos, G1_29_JointIndex) -> qpos MuJoCo VÉRIFIÉ par
découverte réelle (list_joints.py) : les mains s'intercalent entre les
deux bras dans le XML (qpos 29-35 = main gauche), donc le bras droit est
à qpos 36-42, pas un simple offset.

    /home/unitree/miniconda3/envs/lerobot/bin/python render_gesture_video.py \
        <chemin_pkl> <chemin_video_sortie.mp4> [camera]

À lancer avec l'interpréteur conda env "lerobot" (seul avec mujoco +
unitree_lerobot importables ensemble, voir état des lieux du 2026-08-17).
"""
import sys
import pickle
from pathlib import Path
import numpy as np
import mujoco
import imageio

XML_PATH = str(Path(__file__).parent / "g1_model" / "g1_mocap_29dof_with_hands.xml")

# qpos_adr des 29 DoF corps, dans l'ordre G1_29_JointIndex (colonnes du
# .pkl) -> confirmé par list_joints.py le 2026-08-17, pas calculé par offset.
QPOS_ADR = [
    7, 8, 9, 10, 11, 12,          # jambe gauche — jamais écrite (voir IDX_IGNORES plus bas)
    13, 14, 15, 16, 17, 18,       # jambe droite — idem
    19, 20, 21,                   # taille yaw/roll/pitch — jamais écrite non plus (2026-12-14)
    22, 23, 24, 25, 26, 27, 28,   # bras gauche (épaule pitch/roll/yaw, coude, poignet roll/pitch/yaw)
    36, 37, 38, 39, 40, 41, 42,   # bras droit — décalé après la main gauche (qpos 29-35) dans le XML
]
IDX_IGNORES = range(0, 15)  # indices dans QPOS_ADR/dof_pos à IGNORER : jambes et taille, jamais pilotées

WIDTH, HEIGHT = 480, 640  # vertical, cohérent avec les vignettes de l'app (96x128)
FPS_RENDU = 24

# Aucune caméra nommée dans le XML (vérifié : m.ncam == 0) — angles de
# caméra libre calculés à la main. PAS GARANTIS bien cadrés au premier
# essai (aucun moyen de prévisualiser le rendu avant de le voir tourner
# sur le vrai robot) — à ajuster selon le retour visuel réel.
CAMERA_PRESETS = {
    "face":          {"azimuth": 0,  "elevation": -10, "distance": 2.2, "lookat": [0.0, 0.0, 0.9]},
    "trois_quarts":  {"azimuth": 45, "elevation": -15, "distance": 2.4, "lookat": [0.0, 0.0, 0.9]},
    "profil":        {"azimuth": 90, "elevation": -10, "distance": 2.2, "lookat": [0.0, 0.0, 0.9]},
    "dessus":        {"azimuth": 90, "elevation": -75, "distance": 1.8, "lookat": [0.0, 0.0, 0.7]},
}


def main():
    if len(sys.argv) < 3:
        print("usage: render_gesture_video.py <pkl> <sortie.mp4> [camera]")
        return 1
    pkl_path, out_path = sys.argv[1], sys.argv[2]
    camera_name = sys.argv[3] if len(sys.argv) > 3 else "trois_quarts"
    if camera_name not in CAMERA_PRESETS:
        print(f"caméra inconnue '{camera_name}', valeurs possibles : {list(CAMERA_PRESETS)}")
        return 1

    with open(pkl_path, "rb") as f:
        data = pickle.load(f)
    q = np.asarray(data["dof_pos"], dtype=np.float64)
    if q.ndim != 2 or q.shape[1] != 29:
        print(f"dof_pos a la forme {q.shape}, attendu (N, 29)")
        return 1
    fps_source = float(data.get("fps", 30.0))

    model = mujoco.MjModel.from_xml_path(XML_PATH)
    # Le framebuffer offscreen par défaut du modèle est 640x480 (paysage) —
    # trop petit en hauteur pour notre rendu portrait (480x640). On
    # l'agrandit avant de créer le Renderer, sinon mujoco refuse.
    model.vis.global_.offwidth = WIDTH
    model.vis.global_.offheight = HEIGHT
    mj_data = mujoco.MjData(model)

    # Le modèle a un vrai keyframe de pose debout nommé "stand" (vérifié :
    # root z=0.79, coudes fléchis) — fallback sur "home" par précaution
    # si jamais un autre modèle est utilisé un jour, sinon qpos=0.
    key_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, "stand")
    if key_id < 0:
        key_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, "home")
    if key_id >= 0:
        mujoco.mj_resetDataKeyframe(model, mj_data, key_id)
    else:
        mujoco.mj_resetData(model, mj_data)

    renderer = mujoco.Renderer(model, height=HEIGHT, width=WIDTH)

    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    preset = CAMERA_PRESETS[camera_name]
    cam.azimuth = preset["azimuth"]
    cam.elevation = preset["elevation"]
    cam.distance = preset["distance"]
    cam.lookat[:] = preset["lookat"]

    step = max(1, round(fps_source / FPS_RENDU))
    frames = []
    for i in range(0, len(q), step):
        for j, adr in enumerate(QPOS_ADR):
            if j in IDX_IGNORES:
                continue  # jambes : jamais écrites, restent à la pose de repos
            mj_data.qpos[adr] = q[i, j]
        mujoco.mj_forward(model, mj_data)
        renderer.update_scene(mj_data, camera=cam)
        frames.append(renderer.render())

    imageio.mimsave(out_path, frames, fps=FPS_RENDU, codec="libx264", quality=6)
    print(f"vidéo écrite : {out_path} ({len(frames)} frames, jambes non pilotées)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
