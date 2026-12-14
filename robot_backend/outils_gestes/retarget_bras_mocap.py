"""Retarget bras seuls : mocap brut (positions de joints, squelette Mixamo) -> G1 29 DoF.

Pourquoi : les fichiers mocap bruts de video2robt (liste de frames {os: [position, rotation]})
ne passent pas bien dans GMR (config fbx_offline prévue pour OptiTrack : robot accroupi,
bras en butée). Comme l'app ne pilote que les bras, on fait une IK de position sur les
14 DoF des bras seulement :
  - repère du torse reconstruit depuis les positions (épaules + colonne), donc indépendant
    des conventions d'orientation des os ;
  - cibles coude / poignet / main = directions humaines remises aux longueurs du G1 ;
  - évitement de collision bras/torse et bras/bras (marge 4 cm, zone tampon) ;
  - lissage léger (moyenne glissante 5 images).
Jambes et taille sont mises à zéro (jamais pilotées par play_motion.py).

Usage :
    python retarget_bras_mocap.py source.pkl sortie_gmr.pkl [fps=30] --xml chemin/g1_mocap_29dof.xml
Le modèle g1_mocap_29dof.xml (+ meshes) est celui de GMR (assets/unitree_g1).
"""
import sys, pickle, argparse, numpy as np, mujoco
ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst"); ap.add_argument("fps", nargs="?", type=int, default=30)
ap.add_argument("--xml", required=True)
ap.add_argument("--lissage", type=int, default=5, help="fenêtre de la moyenne glissante (images, impair)")
A = ap.parse_args(); src, dst, fps, XML = A.src, A.dst, A.fps, A.xml
fr = pickle.load(open(src, "rb"))
m = mujoco.MjModel.from_xml_path(XML); d = mujoco.MjData(m)
P = lambda f, b: np.array(f[b][0], float)
def nrm(v): return v / np.linalg.norm(v)
def torso_frame(f):
    y = nrm(P(f, "LeftArm") - P(f, "RightArm"))
    z = P(f, "Neck") - P(f, "Hips"); z = nrm(z - y * (z @ y))
    return np.stack([np.cross(y, z), y, z], 1)  # colonnes x avant, y gauche, z haut
d.qpos[:] = 0; d.qpos[3] = 1; d.qpos[2] = 0.79; mujoco.mj_forward(m, d)
R_t = d.xmat[m.body("torso_link").id].reshape(3, 3)
SIDES = {}
for s, S in (("left", "Left"), ("right", "Right")):
    bid = {k: m.body(f"{s}_{k}").id for k in ("shoulder_roll_link", "elbow_link", "wrist_roll_link", "rubber_hand")}
    x = {k: d.xpos[v].copy() for k, v in bid.items()}
    L = [np.linalg.norm(x["elbow_link"] - x["shoulder_roll_link"]), np.linalg.norm(x["wrist_roll_link"] - x["elbow_link"]),
         np.linalg.norm(x["rubber_hand"] - x["wrist_roll_link"])]
    j0 = m.joint(f"{s}_shoulder_pitch_joint").id
    dofs = np.arange(m.jnt_dofadr[j0], m.jnt_dofadr[j0] + 7); qadr = np.arange(m.jnt_qposadr[j0], m.jnt_qposadr[j0] + 7)
    rng = m.jnt_range[j0:j0 + 7]
    SIDES[s] = (S, bid, L, dofs, qadr, rng)
out = np.zeros((len(fr), 29)); q = d.qpos.copy()
W = np.array([1.0, 1.0, 0.4]); MARGE = 0.04
isarm = lambda b: any(k in m.body(b).name for k in ("shoulder", "elbow", "wrist", "hand"))
side = lambda b: m.body(b).name.split("_")[0]
G = [g for g in range(m.ngeom) if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_PLANE and m.geom_bodyid[g] > 1]
PAIRS = [(a, b) for a in G for b in G if a < b and isarm(m.geom_bodyid[a]) and m.geom_bodyid[a] != m.geom_bodyid[b]
         and not (isarm(m.geom_bodyid[b]) and side(m.geom_bodyid[a]) == side(m.geom_bodyid[b]))
         and m.body_parentid[m.geom_bodyid[a]] != m.geom_bodyid[b] and m.body_parentid[m.geom_bodyid[b]] != m.geom_bodyid[a]
         and "shoulder_pitch" not in m.body(m.geom_bodyid[a]).name + m.body(m.geom_bodyid[b]).name]
ALLD = np.concatenate([SIDES[s][3] for s in SIDES]); ALLQ = np.concatenate([SIDES[s][4] for s in SIDES])
ALLR = np.vstack([SIDES[s][5] for s in SIDES])
def proches(seuil):
    # gradient de la distance signée par différences finies (fiable aussi en interpénétration)
    proches_ = [(a, b, dist) for a, b in PAIRS for dist in [mujoco.mj_geomDistance(m, d, a, b, seuil, None)] if dist < seuil]
    if not proches_: return []
    q0 = d.qpos.copy(); h = 1e-4; G_ = np.zeros((len(proches_), len(ALLD)))
    for k, qa in enumerate(ALLQ):
        d.qpos[:] = q0; d.qpos[qa] += h; mujoco.mj_kinematics(m, d)
        for r, (a, b, dist) in enumerate(proches_):
            G_[r, k] = (mujoco.mj_geomDistance(m, d, a, b, seuil + 0.05, None) - dist) / h
    d.qpos[:] = q0; mujoco.mj_kinematics(m, d); mujoco.mj_comPos(m, d)
    return [(G_[r], dist) for r, (a, b, dist) in enumerate(proches_)]
def solve(targets, iters, coll):
    for it in range(iters):
        d.qpos[:] = q; mujoco.mj_kinematics(m, d); mujoco.mj_comPos(m, d)
        Js, es = [], []
        for w, (b, t) in targets:
            jp = np.zeros((3, m.nv)); mujoco.mj_jac(m, d, jp, None, d.xpos[b], b)
            Js.append(w * jp[:, ALLD]); es.append(w * (t - d.xpos[b]))
        if coll:
            for jr, dist in proches(MARGE + 0.03):
                # zone tampon : sous la marge on repousse, au-dessus on interdit seulement de se rapprocher
                Js.append(30 * jr[None]); es.append(np.array([30 * max(MARGE + 0.005 - dist, 0.0)]))
        J = np.vstack(Js); e = np.concatenate(es)
        neutre = np.tile([0, 0, 0, 0, 1, 1, 1], 2)
        reg = np.diag(np.where(neutre, 2e-2, 1e-3))
        dq = np.linalg.solve(J.T @ J + reg, J.T @ e - reg @ (q[ALLQ] * neutre))
        nd = np.linalg.norm(dq)
        if nd > 0.1: dq *= 0.1 / nd
        q[ALLQ] = np.clip(q[ALLQ] + dq, ALLR[:, 0], ALLR[:, 1])
        if np.linalg.norm(dq) < 1e-5: break
    return e
nb_corr = 0
for i, f in enumerate(fr):
    Rh = torso_frame(f)
    targets = []
    d.qpos[:] = q; mujoco.mj_forward(m, d)
    for s, (S, bid, L, dofs, qadr, rng) in SIDES.items():
        sh = P(f, S + "Arm"); el = P(f, S + "ForeArm"); wr = P(f, S + "Hand"); ha = P(f, S + "HandMiddle1")
        v = [Rh.T @ nrm(el - sh), Rh.T @ nrm(wr - el), Rh.T @ nrm(ha - wr)]
        base = d.xpos[bid["shoulder_roll_link"]].copy()
        t_el = base + R_t @ (v[0] * L[0]); t_wr = t_el + R_t @ (v[1] * L[1]); t_ha = t_wr + R_t @ (v[2] * L[2])
        targets += [(W[0], (bid["elbow_link"], t_el)), (W[1], (bid["wrist_roll_link"], t_wr)), (W[2], (bid["rubber_hand"], t_ha))]
    d.qpos[:] = q; mujoco.mj_forward(m, d)
    if proches(MARGE): nb_corr += 1
    e = solve(targets, 40, True)
    out[i] = q[7:]
# lissage léger (moyenne glissante, 5 images par défaut) pour gommer les sauts dus à l'évitement
k = A.lissage; pad = np.pad(out, ((k // 2, k // 2), (0, 0)), mode="edge")
out = np.stack([pad[i:i + len(out)] for i in range(k)]).mean(0)
print("images corrigées par l'évitement :", nb_corr)
res = {"fps": fps, "num_frames": len(out), "robot_type": "unitree_g1",
       "root_pos": np.tile([0, 0, 0.79], (len(out), 1)), "root_rot": np.tile([0, 0, 0, 1.0], (len(out), 1)),
       "dof_pos": out, "local_body_pos": None, "link_body_list": None,
       "note": "bras seuls, IK de position depuis mocap Mixamo (jambes et taille à zéro, non pilotées)"}
pickle.dump(res, open(dst, "wb"), protocol=4)
def pire(Q):
    w = (1.0, None, None)
    for i in range(len(Q)):
        d.qpos[:] = 0; d.qpos[2] = 0.79; d.qpos[3] = 1; d.qpos[7:] = Q[i]; mujoco.mj_forward(m, d)
        for a, b in PAIRS:
            x = mujoco.mj_geomDistance(m, d, a, b, 0.1, None)
            if x < w[0]: w = (x, i, m.body(m.geom_bodyid[a]).name + "/" + m.body(m.geom_bodyid[b]).name)
    return w
w = pire(out)
print(dst, out.shape, "distance mini bras (m): %.3f" % w[0], w[1:])
