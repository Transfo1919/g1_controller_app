"""Exporte, pour chaque geste de l'app, ses vidéos d'aperçu en .mov et une planche de poses IK.

Pour chaque geste de la liste :
  videos/<catégorie>/<geste>.mov             une vidéo légère : les 4 vues d'aperçu en
                                             mosaïque 2x2 (face, trois quarts / profil,
                                             dessus), 480x640, 12 i/s, H.264 très compressé
                                             (~20 fois plus léger que les 4 vidéos d'origine)
  poses_ik/<catégorie>/<geste>.png           squelette du G1 calculé par cinématique directe
                                             à 5 instants, de face et de profil, avec la
                                             source mocap au-dessus quand elle existe
Comme sur le robot, seuls les bras bougent : jambes et taille restent à la pose de repos.

Usage :
    python exporter_apercus.py DOSSIER_VIDEOS_MP4 DOSSIER_GESTES liste.txt DOSSIER_APERCUS --xml modele.xml
Les .mp4 sont nommés comme dans preview_cache/ : <catégorie>__<geste>__<caméra>.mp4.
"""
import argparse, pickle, subprocess
from pathlib import Path
import numpy as np, mujoco
import imageio_ffmpeg
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

CAMERAS = ["face", "trois_quarts", "profil", "dessus"]
JOINTS_29 = [
    "left_hip_pitch_joint", "left_hip_roll_joint", "left_hip_yaw_joint",
    "left_knee_joint", "left_ankle_pitch_joint", "left_ankle_roll_joint",
    "right_hip_pitch_joint", "right_hip_roll_joint", "right_hip_yaw_joint",
    "right_knee_joint", "right_ankle_pitch_joint", "right_ankle_roll_joint",
    "waist_yaw_joint", "waist_roll_joint", "waist_pitch_joint",
    "left_shoulder_pitch_joint", "left_shoulder_roll_joint", "left_shoulder_yaw_joint", "left_elbow_joint",
    "left_wrist_roll_joint", "left_wrist_pitch_joint", "left_wrist_yaw_joint",
    "right_shoulder_pitch_joint", "right_shoulder_roll_joint", "right_shoulder_yaw_joint", "right_elbow_joint",
    "right_wrist_roll_joint", "right_wrist_pitch_joint", "right_wrist_yaw_joint",
]
OS_SOURCE = [("Hips", "Spine"), ("Spine", "Spine1"), ("Spine1", "Spine2"), ("Spine2", "Neck"), ("Neck", "Head"),
             ("Spine2", "LeftShoulder"), ("LeftShoulder", "LeftArm"), ("LeftArm", "LeftForeArm"), ("LeftForeArm", "LeftHand"),
             ("Spine2", "RightShoulder"), ("RightShoulder", "RightArm"), ("RightArm", "RightForeArm"), ("RightForeArm", "RightHand"),
             ("Hips", "LeftUpLeg"), ("LeftUpLeg", "LeftLeg"), ("LeftLeg", "LeftFoot"),
             ("Hips", "RightUpLeg"), ("RightUpLeg", "RightLeg"), ("RightLeg", "RightFoot")]


class SqueletteG1:
    """Points du squelette du G1 (cinématique directe), bras pilotés, reste à la pose 'stand'."""

    def __init__(self, xml):
        self.m = m = mujoco.MjModel.from_xml_path(xml)
        self.d = mujoco.MjData(m)
        k = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_KEY, "stand")
        self.q0 = m.key_qpos[k].copy() if k >= 0 else self.d.qpos.copy()
        self.adr = [m.joint(n).qposadr[0] for n in JOINTS_29]
        self.b = lambda n: m.body(n).id

    def points(self, dof29):
        m, d = self.m, self.d
        d.qpos[:] = self.q0
        for j in range(15, 29):
            d.qpos[self.adr[j]] = dof29[j]
        mujoco.mj_kinematics(m, d)
        P = lambda n: d.xpos[self.b(n)].copy()
        epaules = (P("left_shoulder_pitch_link") + P("right_shoulder_pitch_link")) / 2
        segs = [("pelvis", P("pelvis"), "torse", P("torso_link")), ("torse", P("torso_link"), "cou", epaules),
                ("cou", epaules, "tete", epaules + np.array([0, 0, 0.16]))]
        for s in ("left", "right"):
            main = (P(f"{s}_index_2") + P(f"{s}_middle_2") + P(f"{s}_ring_2")) / 3
            chaine = [epaules, P(f"{s}_shoulder_roll_link"), P(f"{s}_elbow_link"), P(f"{s}_wrist_roll_link"),
                      P(f"{s}_wrist_yaw_link"), main]
            jambe = [P("pelvis"), P(f"{s}_hip_roll_link"), P(f"{s}_knee_link"), P(f"{s}_ankle_roll_link")]
            for c in (chaine, jambe):
                for a, b in zip(c[:-1], c[1:]):
                    segs.append((s, a, s, b))
        return segs


def dessiner_g1(ax, segs, vue):
    h = 1 if vue == "face" else 0          # face : axe y du robot ; profil : axe x (avant vers la droite)
    for c0, a, c1, b in segs:
        col = "r" if c1 == "right" else ("b" if c1 == "left" else "k")
        ax.plot([a[h], b[h]], [a[2], b[2]], col, lw=2.2, solid_capstyle="round")
        ax.plot([b[h]], [b[2]], "o", color=col, ms=2.5)
    ax.set_aspect("equal"); ax.set_xlim(-0.75, 0.75); ax.set_ylim(0, 1.6); ax.set_xticks([]); ax.set_yticks([])


def planche_ik(sq, Q, fps, source, titre, png):
    idx = np.linspace(0, len(Q) - 1, 5).astype(int)
    lignes = (["source"] if source is not None else []) + ["face", "profil"]
    fig, ax = plt.subplots(len(lignes), 5, figsize=(12, 2.7 * len(lignes)), squeeze=False)
    for k, i in enumerate(idx):
        segs = sq.points(Q[i])
        for r, vue in enumerate(lignes):
            a = ax[r, k]
            if vue == "source":
                j = min(int(round(i * (len(source) - 1) / max(len(Q) - 1, 1))), len(source) - 1)
                f = source[j]
                for b0, b1 in OS_SOURCE:
                    if b0 in f and b1 in f:
                        p0, p1 = np.array(f[b0][0]), np.array(f[b1][0])
                        a.plot([p0[0], p1[0]], [p0[2], p1[2]], "r" if "Right" in b1 else ("b" if "Left" in b1 else "k"))
                a.set_aspect("equal"); a.set_xlim(-1, 1); a.set_ylim(0, 2); a.set_xticks([]); a.set_yticks([])
                a.set_title(f"source mocap {j}", fontsize=8)
            else:
                dessiner_g1(a, segs, vue)
                a.set_title(f"G1 {vue}  t = {i / fps:.1f} s", fontsize=8)
    fig.suptitle(titre + "   (rouge = droite, bleu = gauche)", fontsize=10)
    fig.tight_layout(); fig.savefig(png, dpi=70); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos"); ap.add_argument("gestes"); ap.add_argument("liste"); ap.add_argument("sortie")
    ap.add_argument("--xml", required=True)
    A = ap.parse_args()
    videos, gestes, sortie = Path(A.videos), Path(A.gestes), Path(A.sortie)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    sq = SqueletteG1(A.xml)
    noms = [l.strip().lstrip("./") for l in open(A.liste, encoding="utf-8") if l.strip().endswith(".pkl")]
    for g in noms:
        cat, f = g.split("/", 1); stem = Path(f).stem
        srcs = [videos / f"{cat}__{stem}__{c}.mp4" for c in CAMERAS]
        dst = sortie / "videos" / cat / f"{stem}.mov"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if all(p.is_file() for p in srcs) and not dst.is_file():
            entrees = [a for p in srcs for a in ("-i", str(p))]
            filtre = ("[0]scale=240:320[a];[1]scale=240:320[b];[2]scale=240:320[c];[3]scale=240:320[d];"
                      "[a][b][c][d]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0,fps=12")
            subprocess.run([ffmpeg, "-loglevel", "error", "-y", *entrees, "-filter_complex", filtre,
                            "-c:v", "libx264", "-preset", "slow", "-crf", "34", "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart", str(dst)], check=True)
        d = pickle.load(open(gestes / g, "rb"))
        Q = np.asarray(d["dof_pos"], float); fps = float(d.get("fps", 30.0))
        source = None
        brut = gestes / cat / "mocap_brut" / f.replace("_gmr.pkl", ".pkl")
        if f.endswith("_gmr.pkl") and brut.is_file():
            s = pickle.load(open(brut, "rb")); source = s if isinstance(s, list) else None
        png = sortie / "poses_ik" / cat / f"{stem}.png"; png.parent.mkdir(parents=True, exist_ok=True)
        planche_ik(sq, Q, fps, source, f"{g}   {len(Q) / fps:.1f} s", png)
        print(g, flush=True)


if __name__ == "__main__":
    main()
