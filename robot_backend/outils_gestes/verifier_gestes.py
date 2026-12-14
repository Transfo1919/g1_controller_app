"""Vérifie tous les gestes de bras de GESTURES_ROOT, tels que play_motion.py les jouerait.

Pour chaque .pkl (un sous-dossier = une catégorie, comme dans server.py) :
  - lisible par play_motion.py ? (dict GMR avec 'fps' et 'dof_pos' (N, 29))
  - articulations des bras hors des butées du modèle
  - vitesse articulaire maximale des bras (rad/s)
  - distance minimale bras/torse, bras/bras et bras/jambes, avec jambes et taille à zéro
    (c'est ce que fait le robot : seuls les bras sont joués)
  - amplitude jambes/taille ignorée (un geste qui repose surtout dessus rendra peu)
  - une planche PNG : le G1 à 5 instants (et la source mocap au-dessus si elle existe,
    pour les fichiers convertis par retarget_bras_mocap.py)
Écrit planches/<catégorie>/<geste>.png et RAPPORT.md dans le dossier de sortie.

Usage :
    python verifier_gestes.py DOSSIER_GESTES DOSSIER_SORTIE --xml chemin/g1_mocap_29dof.xml
"""
import argparse, pickle, sys
from pathlib import Path
import numpy as np, mujoco
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

SEUIL_COLLISION = 0.0     # m : interpénétration
SEUIL_PROCHE = 0.02       # m : trop près (les mains réelles sont plus grosses que le modèle)
SEUIL_VITESSE = 8.0       # rad/s
SEUIL_BUTEE = 0.05        # rad au-delà de la butée
EXCLUS = {"__pycache__", "mains", "asap_origine", "preview_cache"}

OS_SOURCE = [("Hips", "Spine"), ("Spine", "Spine1"), ("Spine1", "Spine2"), ("Spine2", "Neck"), ("Neck", "Head"),
             ("Spine2", "LeftShoulder"), ("LeftShoulder", "LeftArm"), ("LeftArm", "LeftForeArm"), ("LeftForeArm", "LeftHand"),
             ("Spine2", "RightShoulder"), ("RightShoulder", "RightArm"), ("RightArm", "RightForeArm"), ("RightForeArm", "RightHand"),
             ("Hips", "LeftUpLeg"), ("LeftUpLeg", "LeftLeg"), ("LeftLeg", "LeftFoot"),
             ("Hips", "RightUpLeg"), ("RightUpLeg", "RightLeg"), ("RightLeg", "RightFoot")]


def charger(p):
    with open(p, "rb") as f:
        d = pickle.load(f)
    if isinstance(d, list):
        return None, d, "mocap brut (liste de frames), à convertir avec retarget_bras_mocap.py"
    if not isinstance(d, dict) or "fps" not in d or "dof_pos" not in d:
        return None, None, "pas un GMR retargeté (clé 'fps' ou 'dof_pos' absente)"
    q = np.asarray(d["dof_pos"], float)
    if q.ndim != 2 or q.shape[1] != 29:
        return None, None, f"dof_pos de forme {q.shape}, attendu (N, 29)"
    return d, q, None


class Modele:
    def __init__(self, xml):
        self.m = m = mujoco.MjModel.from_xml_path(xml)
        self.d = mujoco.MjData(m)
        self.rng = m.jnt_range[1 + 15:1 + 29]  # joint 0 = racine libre
        bras = lambda b: any(k in m.body(b).name for k in ("shoulder", "elbow", "wrist", "hand"))
        cote = lambda b: m.body(b).name.split("_")[0]
        G = [g for g in range(m.ngeom) if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_PLANE and m.geom_bodyid[g] > 1]
        nom = lambda g: m.body(m.geom_bodyid[g]).name
        self.paires = [(a, b) for a in G for b in G if a < b and bras(m.geom_bodyid[a])
                       and m.geom_bodyid[a] != m.geom_bodyid[b]
                       and not (bras(m.geom_bodyid[b]) and cote(m.geom_bodyid[a]) == cote(m.geom_bodyid[b]))
                       and m.body_parentid[m.geom_bodyid[a]] != m.geom_bodyid[b]
                       and m.body_parentid[m.geom_bodyid[b]] != m.geom_bodyid[a]
                       and "shoulder_pitch" not in nom(a) + nom(b)]
        self.nom = nom
        self.rd = mujoco.Renderer(m, 300, 300)
        self.cam = mujoco.MjvCamera(); self.cam.distance = 2.4; self.cam.elevation = -5; self.cam.azimuth = 180

    def poser(self, bras14):
        d = self.d; d.qpos[:] = 0; d.qpos[2] = 0.79; d.qpos[3] = 1; d.qpos[7 + 15:] = bras14
        mujoco.mj_forward(self.m, d)

    def distance_mini(self, Q, pas):
        pire = (1.0, None, "")
        for i in range(0, len(Q), pas):
            self.poser(Q[i])
            for a, b in self.paires:
                x = mujoco.mj_geomDistance(self.m, self.d, a, b, 0.1, None)
                if x < pire[0]:
                    pire = (x, i, f"{self.nom(a)} / {self.nom(b)}")
        return pire

    def image(self, bras14):
        self.poser(bras14); self.cam.lookat[:] = [0, 0, 1.0]
        self.rd.update_scene(self.d, self.cam); return self.rd.render()


def planche(mod, Q, source, titre, png):
    idx = np.linspace(0, len(Q) - 1, 5).astype(int)
    lignes = 2 if source is not None else 1
    fig, ax = plt.subplots(lignes, 5, figsize=(13, 2.9 * lignes), squeeze=False)
    for k, i in enumerate(idx):
        if source is not None:
            j = min(int(round(i * (len(source) - 1) / max(len(Q) - 1, 1))), len(source) - 1)
            a = ax[0, k]; f = source[j]
            for b0, b1 in OS_SOURCE:
                if b0 in f and b1 in f:
                    p0, p1 = np.array(f[b0][0]), np.array(f[b1][0])
                    a.plot([p0[0], p1[0]], [p0[2], p1[2]], "r" if "Right" in b1 else ("b" if "Left" in b1 else "k"))
            a.set_aspect("equal"); a.set_xlim(-1, 1); a.set_ylim(0, 2); a.set_title(f"source {j}", fontsize=9)
        g = ax[lignes - 1, k]; g.imshow(mod.image(Q[i])); g.axis("off"); g.set_title(f"G1 {i}", fontsize=9)
    fig.suptitle(titre, fontsize=10); fig.tight_layout(); fig.savefig(png, dpi=60); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gestes"); ap.add_argument("sortie"); ap.add_argument("--xml", required=True)
    A = ap.parse_args()
    racine, sortie = Path(A.gestes), Path(A.sortie)
    mod = Modele(A.xml)
    lignes = []
    for cat in sorted(p for p in racine.iterdir() if p.is_dir() and p.name not in EXCLUS):
        for p in sorted(cat.glob("*.pkl")):
            rel = f"{cat.name}/{p.name}"
            try:
                d, Q, err = charger(p)
            except Exception as e:  # noqa: BLE001
                d, Q, err = None, None, f"illisible : {e}"
            if err:
                lignes.append((cat.name, p.name, "ILLISIBLE", "", "", "", "", "", err)); print(rel, "->", err); continue
            fps = float(d["fps"]); n = len(Q); bras = Q[:, 15:]
            ign = np.ptp(Q[:, :15], axis=0).max() if n > 1 else 0.0
            vit = (np.abs(np.diff(bras, axis=0)).max() * fps) if n > 1 else 0.0
            exces = np.maximum(mod.rng[:, 0] - bras, bras - mod.rng[:, 1]).max()
            dist, i_d, paire = mod.distance_mini(bras, max(1, n // 300))
            notes = []
            if dist < SEUIL_COLLISION: notes.append(f"collision {dist * 100:.1f} cm image {i_d} ({paire})")
            elif dist < SEUIL_PROCHE: notes.append(f"bras à {dist * 100:.1f} cm image {i_d} ({paire})")
            if vit > SEUIL_VITESSE: notes.append(f"vitesse {vit:.1f} rad/s")
            if exces > SEUIL_BUTEE: notes.append(f"hors butée de {exces:.2f} rad")
            if np.ptp(bras, axis=0).max() < 0.15: notes.append("bras quasi immobiles")
            if ign > 0.35: notes.append(f"jambes/taille ignorées (amplitude {ign:.2f} rad)")
            grave = dist < SEUIL_COLLISION or vit > SEUIL_VITESSE or exces > SEUIL_BUTEE
            statut = "COLLISION" if dist < SEUIL_COLLISION else ("ATTENTION" if grave or dist < SEUIL_PROCHE else "OK")
            source = None
            brut = p.with_name(p.name.replace("_gmr.pkl", ".pkl"))
            if brut != p and brut.exists():
                try:
                    s = pickle.load(open(brut, "rb")); source = s if isinstance(s, list) else None
                except Exception:  # noqa: BLE001
                    pass
            png = sortie / "planches" / cat.name / (p.stem + ".png"); png.parent.mkdir(parents=True, exist_ok=True)
            planche(mod, bras, source, f"{rel}   [{statut}]   {n / fps:.1f} s   (rouge = droite, bleu = gauche)", png)
            lignes.append((cat.name, p.name, statut, f"{n / fps:.1f}", f"{vit:.1f}", f"{dist * 100:.1f}",
                           f"{exces:.2f}" if exces > 0 else "0", f"[voir](planches/{cat.name}/{p.stem}.png)".replace(" ", "%20"),
                           "; ".join(notes)))
            print(rel, statut, "; ".join(notes))
    compte = {s: sum(1 for l in lignes if l[2] == s) for s in ("OK", "ATTENTION", "COLLISION", "ILLISIBLE")}
    with open(sortie / "RAPPORT.md", "w", encoding="utf-8") as f:
        f.write("# Vérification des gestes de bras\n\n")
        f.write("Généré par `outils_gestes/verifier_gestes.py`. Chaque geste est évalué tel que `play_motion.py` "
                "le joue : bras seuls, jambes et taille au contrôleur d'équilibre (à zéro dans la simulation).\n\n")
        f.write("Seuils : collision si distance < 0 ; ATTENTION si bras à moins de 2 cm, vitesse > 8 rad/s "
                "ou dépassement de butée > 0,05 rad. Les mains réelles sont plus grosses que celles du modèle : "
                "une distance faible mérite un essai prudent. Vitesse : le contrôleur de bras (unitree_lerobot, "
                "robot_arm.py) écrête à 20 rad/s puis 30 rad/s, donc au-delà le geste prend du retard ; le seuil de "
                "8 rad/s signale surtout un geste brusque. Hors butée : la consigne dépasse les limites du modèle, "
                "et ni play_motion.py ni le contrôleur ne l'écrêtent : le bras force contre sa butée.\n\n")
        f.write(" | ".join(f"{k} : {v}" for k, v in compte.items()) + "\n\n")
        f.write("| Catégorie | Geste | Statut | Durée (s) | Vitesse max (rad/s) | Distance mini (cm) | Hors butée (rad) | Planche | Remarques |\n")
        f.write("|---|---|---|---|---|---|---|---|---|\n")
        ordre = {"COLLISION": 0, "ILLISIBLE": 1, "ATTENTION": 2, "OK": 3}
        for l in sorted(lignes, key=lambda l: (ordre[l[2]], l[0], l[1])):
            f.write("| " + " | ".join(x.replace("|", "/") for x in l) + " |\n")
    print(compte)


if __name__ == "__main__":
    main()
