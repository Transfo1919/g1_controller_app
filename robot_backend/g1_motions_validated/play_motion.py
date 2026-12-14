"""
play_motion.py — Rejoue un mouvement GMR retargeté sur le G1, BRAS UNIQUEMENT, SPORT MODE GARDÉ.

    python3.8 play_motion.py video2robt/victory_pose.pkl --dry-run   # analyse, n'envoie rien
    python3.8 play_motion.py video2robt/victory_pose.pkl             # exécute

POURQUOI JAMAIS LES JAMBES
    En sport mode, le contrôleur d'équilibre embarqué pilote les jambes. Publier un
    lowcmd corps entier (`rt/lowcmd`) entre en conflit avec lui et provoque des
    tremblements. On passe donc par `rt/arm_sdk`, qui mélange les consignes avec
    l'équilibre : les jambes restent TOUJOURS au contrôleur embarqué, et les DoF 0-11
    du fichier sont toujours ignorés.

JAMBES ET TAILLE : jamais pilotées (2026-12-14)
    Le mode corps entier (--jambes=on) et le pilotage de la taille (--taille) ont été
    supprimés : seuls les bras sont joués. Les DoF 0-14 du fichier (jambes et taille)
    sont ignorés, la taille reste au contrôleur d'origine.

FORMAT ATTENDU
    dict avec 'fps', 'num_frames', 'dof_pos' (N, 29) — sortie GMR pour unitree_g1 29 DoF.
    Ordre des DoF identique à G1_29_JointIndex : 0-11 jambes, 12-14 taille, 15-28 bras.

SÉCURITÉ
    • rampe douce de la pose actuelle vers la 1re frame (--ramp, défaut 3 s) : sans elle
      le bras saute d'un coup à la position de départ du mouvement
    • le contrôleur limite déjà la vitesse articulaire (arm_velocity_limit)
    • Ctrl-C et fin de mouvement passent par release_arms() : le poids arm_sdk redescend
      1 -> 0 et l'équilibre reprend les bras en douceur

SUIVI DE TRAJECTOIRE (constaté 2026-08-05, victory_pose.pkl)
    Le gain de position épaule/coude du contrôleur d'origine (kp=80, kd=3, sans
    compensation de gravité) est trop mou pour suivre un geste ample et rapide : le
    coude accusait 52,6° de retard au pic. --kp-epaule/--kd-epaule (défaut 250/5, cf.
    KP_EPAULE_DEFAUT) ramènent ça à 15,7°, sans oscillation constatée. Seuls épaule et
    coude sont concernés — poignets gardent le réglage d'origine.
    Le script enregistre et affiche l'écart réel commandé-vs-atteint après chaque lecture.
"""

import os
import sys
import time
import pickle
import argparse

import numpy as np

sys.path.insert(0, "/home/unitree/unitree_lerobot")

IDX_JAMBES = slice(0, 12)
IDX_TAILLE = slice(12, 15)
IDX_BRAS = slice(15, 29)      # = G1_29_JointArmIndex, 14 articulations

NOMS_BRAS = ["L_sh_pitch", "L_sh_roll", "L_sh_yaw", "L_elbow", "L_wr_roll", "L_wr_pitch",
             "L_wr_yaw", "R_sh_pitch", "R_sh_roll", "R_sh_yaw", "R_elbow", "R_wr_roll",
             "R_wr_pitch", "R_wr_yaw"]
NOMS_TAILLE = ["yaw", "roll", "pitch"]

# Amplitude de taille au-delà de laquelle l'analyse signale qu'elle est ignorée.
SEUIL_TAILLE = 0.15


def _compat_numpy2():
    """Permet à numpy 1.x de relire un pickle écrit par numpy 2.x.

    Les fichiers GMR sont produits ailleurs avec numpy >= 2, qui sérialise ses tableaux
    sous `numpy._core`. Or le SDK DDS n'existe que sous python3.8 (numpy 1.23) et dans
    l'env lerobot (numpy 1.26), qui n'ont que `numpy.core`. On aliase les modules plutôt
    que de dupliquer les fichiers dans un second format.
    """
    import numpy.core.multiarray, numpy.core.numeric
    for ancien, nouveau in (("numpy._core", numpy.core),
                            ("numpy._core.multiarray", numpy.core.multiarray),
                            ("numpy._core.numeric", numpy.core.numeric)):
        sys.modules.setdefault(ancien, nouveau)


def charger(chemin):
    try:
        with open(chemin, "rb") as f:
            d = pickle.load(f)
    except ModuleNotFoundError as e:
        if "numpy._core" not in str(e):
            raise
        _compat_numpy2()
        with open(chemin, "rb") as f:
            d = pickle.load(f)
    for cle in ("fps", "dof_pos"):
        if cle not in d:
            raise ValueError(f"{chemin} : clé '{cle}' absente — ce n'est pas un GMR retargeté")
    q = np.asarray(d["dof_pos"], dtype=np.float64)
    if q.ndim != 2 or q.shape[1] != 29:
        raise ValueError(f"dof_pos a la forme {q.shape}, attendu (N, 29) pour un G1 29 DoF")
    return d, q


def analyser(d, q):
    fps = float(d["fps"])
    n = q.shape[0]
    amp = q.max(axis=0) - q.min(axis=0)
    amp_taille = amp[IDX_TAILLE].max()
    print(f"  robot        : {d.get('robot_type', '?')}")
    print(f"  frames       : {n} à {fps:g} fps  ->  {n / fps:.2f} s")
    print(f"  amplitude    : jambes {amp[IDX_JAMBES].max():.3f} rad | "
          f"taille {amp_taille:.3f} rad | bras {amp[IDX_BRAS].max():.3f} rad")

    print(f"  articulations de bras qui bougent (> 0.15 rad) :")
    for i, nom in enumerate(NOMS_BRAS):
        a = amp[IDX_BRAS][i]
        if a > 0.15:
            col = q[:, 15 + i]
            print(f"     {nom:<12} {col.min():+.3f} -> {col.max():+.3f}   amplitude {a:.3f}")

    if amp_taille > SEUIL_TAILLE:
        print(f"  ⚠ amplitude taille ignorée (taille jamais pilotée) : {amp_taille:.3f} rad")

    if amp[IDX_JAMBES].max() > 0.35:
        print(f"  ⚠ amplitude jambes ignorée (TOUJOURS, sport mode) : "
              f"{amp[IDX_JAMBES].max():.3f} rad — le rendu sera partiel")
    else:
        print(f"  ✓ jambes quasi statiques ({amp[IDX_JAMBES].max():.3f} rad), "
              f"rien de significatif ignoré de ce côté")
    return fps


KP_EPAULE_DEFAUT, KD_EPAULE_DEFAUT = 250.0, 5.0
# Le contrôleur d'origine applique kp_low=80/kd_low=3 à l'épaule et au coude — trop
# mou pour suivre un geste ample et rapide sans compensation de gravité (tauff=0).
# Mesuré le 2026-08-05 sur victory_pose.pkl (coude droit, pic à 6,7 rad/s) :
#   kp=80  -> 52,6° de retard au pic     kp=150 -> 26,8°     kp=250 -> 15,7°, stable,
# sans oscillation aux trois réglages. 250/5 retenu comme défaut du script.


def jouer(q, fps, ramp, maintien, kp_epaule=KP_EPAULE_DEFAUT, kd_epaule=KD_EPAULE_DEFAUT):
    """Rejoue les bras seuls. kp_epaule/kd_epaule : gain épaule+coude uniquement (pas les poignets)."""
    from unitree_lerobot.eval_robot.robot_control.robot_arm import G1_29_JointIndex

    bras = q[:, IDX_BRAS]

    from unitree_lerobot.eval_robot.robot_control.robot_arm import G1_29_ArmController
    ctrl = G1_29_ArmController(motion_mode=True)

    if kp_epaule is not None or kd_epaule is not None:
        epaule_coude = [G1_29_JointIndex.kLeftShoulderPitch, G1_29_JointIndex.kLeftShoulderRoll,
                        G1_29_JointIndex.kLeftShoulderYaw, G1_29_JointIndex.kLeftElbow,
                        G1_29_JointIndex.kRightShoulderPitch, G1_29_JointIndex.kRightShoulderRoll,
                        G1_29_JointIndex.kRightShoulderYaw, G1_29_JointIndex.kRightElbow]
        for id in epaule_coude:
            if kp_epaule is not None:
                ctrl.msg.motor_cmd[id].kp = kp_epaule
            if kd_epaule is not None:
                ctrl.msg.motor_cmd[id].kd = kd_epaule
        print(f"  gain épaule/coude : kp={kp_epaule if kp_epaule is not None else ctrl.kp_low} "
              f"kd={kd_epaule if kd_epaule is not None else ctrl.kd_low} "
              f"(défaut kp={ctrl.kp_low} kd={ctrl.kd_low})")

    # Le thread de souscription doit avoir reçu au moins un lowstate avant de lire
    # la pose courante, sinon get_current_dual_arm_q() part sur un buffer vide.
    for _ in range(200):
        if ctrl.lowstate_buffer.GetData() is not None:
            break
        time.sleep(0.02)
    else:
        raise RuntimeError("aucun lowstate reçu — le robot est-il allumé et sur le bon réseau ?")

    depart = ctrl.get_current_dual_arm_q()

    ecart = np.abs(bras[0] - depart).max()
    print(f"  pose actuelle -> 1re frame : écart max {ecart:.3f} rad, rampe sur {ramp:.1f} s")

    try:
        # 1) rampe douce vers la première frame
        pas = max(1, int(ramp * 100))
        for i in range(pas + 1):
            a = i / pas
            ctrl.ctrl_dual_arm(depart * (1 - a) + bras[0] * a, np.zeros(14))
            time.sleep(ramp / pas)

        # 2) le mouvement, à sa cadence propre — on enregistre aussi la position RÉELLE
        # pour pouvoir mesurer l'écart de suivi, pas seulement supposer.
        print(f"  lecture du mouvement ({len(bras)} frames à {fps:g} fps), bras…")
        periode = 1.0 / fps
        reel = np.zeros_like(bras)
        t0 = time.time()
        for k, cible in enumerate(bras):
            ctrl.ctrl_dual_arm(cible, np.zeros(14))
            reel[k] = ctrl.get_current_dual_arm_q()
            prochain = t0 + (k + 1) * periode
            reste = prochain - time.time()
            if reste > 0:
                time.sleep(reste)
        print(f"  terminé en {time.time() - t0:.2f} s (attendu {len(bras) / fps:.2f} s)")

        ecart = np.abs(bras - reel)
        pic = np.unravel_index(np.argmax(ecart), ecart.shape)
        print(f"  écart de suivi bras (commandé vs réel) — max par articulation :")
        for i, nom in enumerate(NOMS_BRAS):
            e = ecart[:, i].max()
            if e > 0.05:
                print(f"     {nom:<12} {e:.3f} rad ({np.degrees(e):.1f}°) "
                      f"à la frame {ecart[:, i].argmax()}")
        print(f"  pic bras : {NOMS_BRAS[pic[1]]} à la frame {pic[0]}, "
              f"{ecart[pic]:.3f} rad ({np.degrees(ecart[pic]):.1f}°)")

        # 3) maintien de la pose finale, puis restitution
        if maintien > 0:
            print(f"  maintien de la pose finale {maintien:.1f} s…")
            time.sleep(maintien)
    except KeyboardInterrupt:
        print("\n  interruption — restitution des bras")
    finally:
        print("  release_arms() : le poids arm_sdk redescend, l'équilibre reprend le contrôle")
        ctrl.release_arms(duration=2.0)
        time.sleep(2.5)


def main():
    ap = argparse.ArgumentParser(description="Rejoue un GMR retargeté sur le G1 (bras uniquement)")
    ap.add_argument("fichier")
    ap.add_argument("--dry-run", action="store_true", help="analyse seule, n'envoie rien au robot")
    ap.add_argument("--ramp", type=float, default=3.0, help="durée de la rampe initiale (s)")
    ap.add_argument("--maintien", type=float, default=2.0, help="maintien de la pose finale (s)")
    ap.add_argument("--kp-epaule", type=float, default=KP_EPAULE_DEFAUT,
                    help=f"gain de position épaule+coude (défaut {KP_EPAULE_DEFAUT:g}, "
                         f"contrôleur d'origine: 80)")
    ap.add_argument("--kd-epaule", type=float, default=KD_EPAULE_DEFAUT,
                    help=f"gain d'amortissement épaule+coude (défaut {KD_EPAULE_DEFAUT:g}, "
                         f"contrôleur d'origine: 3)")
    args = ap.parse_args()

    chemin = args.fichier if os.path.isabs(args.fichier) else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), args.fichier)
    d, q = charger(chemin)
    print(f"{os.path.basename(chemin)}")
    fps = analyser(d, q)

    if args.dry_run:
        print("  --dry-run : rien n'a été envoyé au robot.")
        return 0

    print(f"\n  ⚠ le robot va bouger : BRAS. Ctrl-C pour interrompre (restitution douce).")
    jouer(q, fps, args.ramp, args.maintien, args.kp_epaule, args.kd_epaule)
    return 0


if __name__ == "__main__":
    sys.exit(main())
