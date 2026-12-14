"""
play_motion.py — Rejoue un mouvement GMR retargeté sur le G1, BRAS (+ TAILLE), SPORT MODE GARDÉ.

    python3.8 play_motion.py video2robt/victory_pose.pkl --dry-run   # analyse, n'envoie rien
    python3.8 play_motion.py video2robt/victory_pose.pkl             # exécute

POURQUOI JAMAIS LES JAMBES (par défaut)
    En sport mode, le contrôleur d'équilibre embarqué pilote les jambes. Publier un
    lowcmd corps entier (`rt/lowcmd`) entre en conflit avec lui et provoque des
    tremblements. On passe donc par `rt/arm_sdk`, qui mélange les consignes avec
    l'équilibre : les jambes restent TOUJOURS au contrôleur embarqué, quel que soit
    --taille. Les DoF 0-11 du fichier sont donc toujours ignorés.

CORPS ENTIER, JAMBES INCLUSES (--jambes=on, 2026-08-18)
    Publier les jambes exige de sortir complètement du sport mode (MotionSwitcherClient.
    ReleaseMode(), comme g1_low_level_example.py) et de piloter TOUT le corps sur
    `rt/lowcmd` (topic "debug", pas "arm_sdk") : plus aucun contrôleur d'équilibre
    embarqué. --jambes=on N'A DE SENS QUE robot suspendu/sur stand — au sol, debout,
    ça le fait tomber. Le script refuse de démarrer sans --confirme-suspendu explicite
    pour ça. Dans ce mode, bras/taille/jambes sont tous écrits directement dans le
    LowCmd_ (plus besoin du mélange arm_sdk ni de waist_controller), et à la fin le
    script ne relâche PAS les gains à zéro (il n'y a plus de contrôleur pour rattraper
    les jambes) : il ramène tout en douceur à la pose de départ et la maintient rigide —
    à toi de repasser en sport mode/debout depuis l'app/mando avant de redescendre le
    robot du stand.

TAILLE (2026-08-05) : jouable en sport mode, comme les bras
    L'exemple officiel Unitree (unitree_sdk2_python/example/g1/high_level/
    g1_arm7_sdk_dds_example.py, lignes 97-100) inclut WaistYaw/Roll/Pitch dans le même
    tableau de joints publiés sur `rt/arm_sdk` que les bras — donc la taille se pilote
    SANS sortir du sport mode. G1_29_ArmController (unitree_lerobot) ne l'expose pas ;
    waist_controller.py le fait via une sous-classe. --taille=auto (défaut) l'active si
    le fichier a une amplitude de taille > SEUIL_TAILLE, sinon la taille reste ignorée
    comme avant, --taille=on/off force le choix.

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
    coude sont concernés — poignets, jambes et taille gardent le réglage d'origine.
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

# Amplitude au-delà de laquelle un fichier est jugé "utiliser vraiment la taille"
# (--taille=auto). En dessous, c'est du bruit de retargeting comme sur victory_pose.pkl
# (0,09 rad de taille, sans intention du geste filmé).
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
        print(f"  taille : amplitude {amp_taille:.3f} rad (> seuil {SEUIL_TAILLE}) — "
              f"jouable avec --taille=auto (défaut) ou --taille=on")
        for i, nom in enumerate(NOMS_TAILLE):
            col = q[:, 12 + i]
            print(f"     {nom:<6} {col.min():+.3f} -> {col.max():+.3f}   "
                  f"amplitude {amp[IDX_TAILLE][i]:.3f}")
    else:
        print(f"  taille : quasi statique ({amp_taille:.3f} rad), ignorée par défaut")

    if amp[IDX_JAMBES].max() > 0.35:
        print(f"  ⚠ amplitude jambes ignorée (TOUJOURS, sport mode) : "
              f"{amp[IDX_JAMBES].max():.3f} rad — le rendu sera partiel")
    else:
        print(f"  ✓ jambes quasi statiques ({amp[IDX_JAMBES].max():.3f} rad), "
              f"rien de significatif ignoré de ce côté")
    return fps, amp_taille > SEUIL_TAILLE


KP_EPAULE_DEFAUT, KD_EPAULE_DEFAUT = 250.0, 5.0
# Le contrôleur d'origine applique kp_low=80/kd_low=3 à l'épaule et au coude — trop
# mou pour suivre un geste ample et rapide sans compensation de gravité (tauff=0).
# Mesuré le 2026-08-05 sur victory_pose.pkl (coude droit, pic à 6,7 rad/s) :
#   kp=80  -> 52,6° de retard au pic     kp=150 -> 26,8°     kp=250 -> 15,7°, stable,
# sans oscillation aux trois réglages. 250/5 retenu comme défaut du script.


def jouer(q, fps, ramp, maintien, kp_epaule=KP_EPAULE_DEFAUT, kd_epaule=KD_EPAULE_DEFAUT,
          utiliser_taille=False, kp_taille=None, kd_taille=None, utiliser_bras=True):
    """kp_epaule/kd_epaule : gain épaule+coude uniquement (pas les poignets).

    utiliser_taille : si True, pilote aussi yaw/roll/pitch de taille via arm_sdk (voir
    waist_controller.py). Sinon la taille reste au contrôleur d'origine (verrouillée sur
    sa position de départ), comme les jambes en permanence.

    utiliser_bras : si False, les bras ne sont JAMAIS commandés — gelés sur leur position
    RÉELLE mesurée au lancement (pas une valeur du fichier, qui imposerait quand même une
    rampe à l'ouverture/fermeture). Sert quand le mouvement des bras du fichier est du
    bruit de retargeting et qu'on ne veut jouer que la taille (ou les jambes, jamais
    pilotées ici de toute façon).
    """
    from unitree_lerobot.eval_robot.robot_control.robot_arm import G1_29_JointIndex

    bras = q[:, IDX_BRAS]
    taille = q[:, IDX_TAILLE] if utiliser_taille else None

    if utiliser_taille:
        from waist_controller import G1_29_ArmWaistController
        ctrl = G1_29_ArmWaistController(motion_mode=True)
        if kp_taille is not None or kd_taille is not None:
            for id in (G1_29_JointIndex.kWaistYaw, G1_29_JointIndex.kWaistRoll,
                      G1_29_JointIndex.kWaistPitch):
                if kp_taille is not None:
                    ctrl.msg.motor_cmd[id].kp = kp_taille
                if kd_taille is not None:
                    ctrl.msg.motor_cmd[id].kd = kd_taille
            print(f"  gain taille : kp={kp_taille if kp_taille is not None else ctrl.kp_high} "
                  f"kd={kd_taille if kd_taille is not None else ctrl.kd_high} "
                  f"(défaut hérité kp={ctrl.kp_high} kd={ctrl.kd_high})")
    else:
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
    depart_taille = ctrl.get_current_waist_q() if utiliser_taille else None

    if not utiliser_bras:
        # Geler MAINTENANT, avant toute autre chose : entre la construction du
        # contrôleur et ce point, le poids arm_sdk est déjà à 1 et publie q_target=0
        # (valeur par défaut de G1_29_ArmController) si on ne fixe rien — ce serait un
        # saut brutal vers une pose bras-le-long-du-corps. On fige donc sur `depart`.
        ctrl.ctrl_dual_arm(depart, np.zeros(14))
        print(f"  bras désactivés : gelés sur la position réelle mesurée")

    ecart = np.abs(bras[0] - depart).max() if utiliser_bras else 0.0
    if utiliser_taille:
        ecart = max(ecart, np.abs(taille[0] - depart_taille).max())
    print(f"  pose actuelle -> 1re frame : écart max {ecart:.3f} rad, rampe sur {ramp:.1f} s")

    try:
        # 1) rampe douce vers la première frame (bras seulement si pilotés)
        pas = max(1, int(ramp * 100))
        for i in range(pas + 1):
            a = i / pas
            if utiliser_bras:
                ctrl.ctrl_dual_arm(depart * (1 - a) + bras[0] * a, np.zeros(14))
            if utiliser_taille:
                ctrl.ctrl_waist(depart_taille * (1 - a) + taille[0] * a)
            time.sleep(ramp / pas)

        # 2) le mouvement, à sa cadence propre — on enregistre aussi la position RÉELLE
        # pour pouvoir mesurer l'écart de suivi, pas seulement supposer.
        segments_actifs = " + ".join(s for s, actif in
                                     (("bras", utiliser_bras), ("taille", utiliser_taille)) if actif)
        print(f"  lecture du mouvement ({len(bras)} frames à {fps:g} fps)"
              f"{', ' + segments_actifs if segments_actifs else ' (rien de piloté)'}…")
        periode = 1.0 / fps
        reel = np.zeros_like(bras)
        reel_taille = np.zeros_like(taille) if utiliser_taille else None
        t0 = time.time()
        for k, cible in enumerate(bras):
            if utiliser_bras:
                ctrl.ctrl_dual_arm(cible, np.zeros(14))
            if utiliser_taille:
                ctrl.ctrl_waist(taille[k])
            reel[k] = ctrl.get_current_dual_arm_q()
            if utiliser_taille:
                reel_taille[k] = ctrl.get_current_waist_q()
            prochain = t0 + (k + 1) * periode
            reste = prochain - time.time()
            if reste > 0:
                time.sleep(reste)
        print(f"  terminé en {time.time() - t0:.2f} s (attendu {len(bras) / fps:.2f} s)")

        if utiliser_bras:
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
        else:
            derive = np.abs(reel - depart)
            print(f"  dérive des bras gelés (devrait rester ~0) : max {derive.max():.3f} rad "
                  f"({np.degrees(derive.max()):.1f}°)")

        if utiliser_taille:
            ecart_t = np.abs(taille - reel_taille)
            pic_t = np.unravel_index(np.argmax(ecart_t), ecart_t.shape)
            print(f"  écart de suivi taille (commandé vs réel) :")
            for i, nom in enumerate(NOMS_TAILLE):
                print(f"     {nom:<6} {ecart_t[:, i].max():.3f} rad "
                      f"({np.degrees(ecart_t[:, i].max()):.1f}°) à la frame {ecart_t[:, i].argmax()}")
            print(f"  pic taille : {NOMS_TAILLE[pic_t[1]]} à la frame {pic_t[0]}, "
                  f"{ecart_t[pic_t]:.3f} rad ({np.degrees(ecart_t[pic_t]):.1f}°)")

        # 3) maintien de la pose finale, puis restitution
        if maintien > 0:
            print(f"  maintien de la pose finale {maintien:.1f} s…")
            time.sleep(maintien)
    except KeyboardInterrupt:
        segs = " + ".join(s for s, actif in
                          (("bras", utiliser_bras), ("taille", utiliser_taille)) if actif) or "rien"
        print(f"\n  interruption — restitution ({segs})")
    finally:
        if utiliser_taille:
            # release_arms() du parent regèle son q_target bras sur la pose MESURÉE avant
            # de faire fondre le poids arm_sdk, pour ne pas repartir d'une valeur figée
            # sur la dernière consigne. waist_controller ne connaît pas ce détail du
            # parent (waist_q_target est une queue distincte) : on reproduit le même geste.
            ctrl.ctrl_waist(ctrl.get_current_waist_q())
        print("  release_arms() : le poids arm_sdk redescend, l'équilibre reprend le contrôle")
        ctrl.release_arms(duration=2.0)
        time.sleep(2.5)


def jouer_corps_entier(q, fps, ramp, maintien, kp_epaule=KP_EPAULE_DEFAUT, kd_epaule=KD_EPAULE_DEFAUT,
                        utiliser_taille=False, kp_taille=None, kd_taille=None, utiliser_bras=True,
                        kp_jambes=None, kd_jambes=None):
    """Lecture corps entier (jambes incluses) hors sport mode, via rt/lowcmd direct.

    À la différence de jouer(), jambes/taille/bras sont tous écrits directement dans le
    LowCmd_ du contrôleur (motion_mode=False) : plus de mélange arm_sdk, plus de
    waist_controller. Ne JAMAIS appeler ceci robot au sol (voir avertissement en tête
    de fichier) — aucun équilibre embarqué dans ce mode.
    """
    from unitree_lerobot.eval_robot.robot_control.robot_arm import G1_29_ArmController, G1_29_JointIndex
    from unitree_sdk2py.comm.motion_switcher.motion_switcher_client import MotionSwitcherClient

    jambes = q[:, IDX_JAMBES]
    bras = q[:, IDX_BRAS]
    taille = q[:, IDX_TAILLE]

    print("  sortie du sport mode (MotionSwitcherClient.ReleaseMode())…")
    msc = MotionSwitcherClient()
    msc.SetTimeout(5.0)
    msc.Init()
    status, result = msc.CheckMode()
    while result and result.get("name"):
        msc.ReleaseMode()
        status, result = msc.CheckMode()
        time.sleep(1)

    ctrl = G1_29_ArmController(motion_mode=False)  # rt/lowcmd, corps entier

    id_jambes = [G1_29_JointIndex.kLeftHipPitch, G1_29_JointIndex.kLeftHipRoll,
                 G1_29_JointIndex.kLeftHipYaw, G1_29_JointIndex.kLeftKnee,
                 G1_29_JointIndex.kLeftAnklePitch, G1_29_JointIndex.kLeftAnkleRoll,
                 G1_29_JointIndex.kRightHipPitch, G1_29_JointIndex.kRightHipRoll,
                 G1_29_JointIndex.kRightHipYaw, G1_29_JointIndex.kRightKnee,
                 G1_29_JointIndex.kRightAnklePitch, G1_29_JointIndex.kRightAnkleRoll]
    id_taille = [G1_29_JointIndex.kWaistYaw, G1_29_JointIndex.kWaistRoll, G1_29_JointIndex.kWaistPitch]

    if kp_jambes is not None or kd_jambes is not None:
        for id in id_jambes:
            if kp_jambes is not None:
                ctrl.msg.motor_cmd[id].kp = kp_jambes
            if kd_jambes is not None:
                ctrl.msg.motor_cmd[id].kd = kd_jambes
        print(f"  gain jambes : kp={kp_jambes if kp_jambes is not None else '(défaut 300)'} "
              f"kd={kd_jambes if kd_jambes is not None else '(défaut 3)'}")
    if kp_taille is not None or kd_taille is not None:
        for id in id_taille:
            if kp_taille is not None:
                ctrl.msg.motor_cmd[id].kp = kp_taille
            if kd_taille is not None:
                ctrl.msg.motor_cmd[id].kd = kd_taille
    if kp_epaule is not None or kd_epaule is not None:
        from unitree_lerobot.eval_robot.robot_control.robot_arm import G1_29_JointIndex as JI
        epaule_coude = [JI.kLeftShoulderPitch, JI.kLeftShoulderRoll, JI.kLeftShoulderYaw, JI.kLeftElbow,
                        JI.kRightShoulderPitch, JI.kRightShoulderRoll, JI.kRightShoulderYaw, JI.kRightElbow]
        for id in epaule_coude:
            if kp_epaule is not None:
                ctrl.msg.motor_cmd[id].kp = kp_epaule
            if kd_epaule is not None:
                ctrl.msg.motor_cmd[id].kd = kd_epaule

    depart_jambes = np.array([ctrl.all_motor_q[id] for id in id_jambes])
    depart_taille = np.array([ctrl.all_motor_q[id] for id in id_taille])
    depart_bras = ctrl.get_current_dual_arm_q()

    def ecrire_jambes(cible):
        for idx, id in enumerate(id_jambes):
            ctrl.msg.motor_cmd[id].q = cible[idx]

    def ecrire_taille(cible):
        for idx, id in enumerate(id_taille):
            ctrl.msg.motor_cmd[id].q = cible[idx]

    if not utiliser_bras:
        ctrl.ctrl_dual_arm(depart_bras, np.zeros(14))
        print("  bras désactivés : gelés sur la position réelle mesurée")

    print(f"  lecture CORPS ENTIER ({len(jambes)} frames à {fps:g} fps) — rampe {ramp:.1f} s…")
    try:
        pas = max(1, int(ramp * 100))
        for i in range(pas + 1):
            a = i / pas
            ecrire_jambes(depart_jambes * (1 - a) + jambes[0] * a)
            if utiliser_taille:
                ecrire_taille(depart_taille * (1 - a) + taille[0] * a)
            if utiliser_bras:
                ctrl.ctrl_dual_arm(depart_bras * (1 - a) + bras[0] * a, np.zeros(14))
            time.sleep(ramp / pas)

        periode = 1.0 / fps
        t0 = time.time()
        for k in range(len(jambes)):
            ecrire_jambes(jambes[k])
            if utiliser_taille:
                ecrire_taille(taille[k])
            if utiliser_bras:
                ctrl.ctrl_dual_arm(bras[k], np.zeros(14))
            prochain = t0 + (k + 1) * periode
            reste = prochain - time.time()
            if reste > 0:
                time.sleep(reste)
        print(f"  terminé en {time.time() - t0:.2f} s (attendu {len(jambes) / fps:.2f} s)")

        if maintien > 0:
            print(f"  maintien de la pose finale {maintien:.1f} s…")
            time.sleep(maintien)
    except KeyboardInterrupt:
        print("\n  interruption — retour à la pose de départ")
    finally:
        print("  retour en douceur à la pose de départ (gains gardés rigides, "
              "PAS de relâchement — aucun équilibre pour rattraper les jambes)…")
        pas = max(2, int(2.0 * 100))
        q_jambes_actuel = np.array([ctrl.msg.motor_cmd[id].q for id in id_jambes])
        q_taille_actuel = np.array([ctrl.msg.motor_cmd[id].q for id in id_taille])
        q_bras_actuel = ctrl.get_current_dual_arm_q()
        for i in range(pas + 1):
            a = i / pas
            ecrire_jambes(q_jambes_actuel * (1 - a) + depart_jambes * a)
            if utiliser_taille:
                ecrire_taille(q_taille_actuel * (1 - a) + depart_taille * a)
            if utiliser_bras:
                ctrl.ctrl_dual_arm(q_bras_actuel * (1 - a) + depart_bras * a, np.zeros(14))
            time.sleep(2.0 / pas)
        print("  pose de départ tenue rigidement. Repasse en sport mode/debout "
              "depuis l'app avant de redescendre le robot du stand.")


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
    ap.add_argument("--bras", choices=["on", "off"], default="on",
                    help="piloter les bras (défaut on). off = gelés sur la position "
                         "réelle mesurée, utile quand le mouvement de bras du fichier "
                         "est du bruit de retargeting")
    ap.add_argument("--taille", choices=["auto", "on", "off"], default="auto",
                    help=f"piloter la taille (yaw/roll/pitch) via arm_sdk. auto (défaut) "
                         f"= actif si amplitude > {SEUIL_TAILLE} rad")
    ap.add_argument("--kp-taille", type=float, default=None,
                    help="gain de position taille (défaut hérité du contrôleur: 300)")
    ap.add_argument("--kd-taille", type=float, default=None,
                    help="gain d'amortissement taille (défaut hérité du contrôleur: 3)")
    ap.add_argument("--jambes", choices=["on", "off"], default="off",
                    help="piloter aussi les jambes (défaut off). on = sort du sport mode "
                         "et pilote TOUT le corps en direct sur rt/lowcmd (plus d'équilibre "
                         "embarqué) — exige --confirme-suspendu, DANGEREUX au sol")
    ap.add_argument("--confirme-suspendu", action="store_true",
                    help="confirme explicitement que le robot est suspendu/sur stand, "
                         "hors sol, pendant toute la lecture — requis avec --jambes=on")
    ap.add_argument("--kp-jambes", type=float, default=None,
                    help="gain de position jambes en mode --jambes=on (défaut hérité: 300)")
    ap.add_argument("--kd-jambes", type=float, default=None,
                    help="gain d'amortissement jambes en mode --jambes=on (défaut hérité: 3)")
    args = ap.parse_args()

    if args.jambes == "on" and not args.confirme_suspendu and not args.dry_run:
        print("  ⚠ --jambes=on exige --confirme-suspendu : le robot DOIT être suspendu/sur "
              "stand, hors sol, pendant toute la lecture (aucun équilibre embarqué dans ce "
              "mode, il tomberait au sol). Relance avec --confirme-suspendu si c'est le cas.")
        return 1

    chemin = args.fichier if os.path.isabs(args.fichier) else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), args.fichier)
    d, q = charger(chemin)
    print(f"{os.path.basename(chemin)}")
    fps, taille_significative = analyser(d, q)

    if args.taille == "auto":
        utiliser_taille = taille_significative
    else:
        utiliser_taille = args.taille == "on"
    utiliser_bras = args.bras == "on"
    print(f"\n  bras {'ACTIVÉS' if utiliser_bras else 'désactivés (gelés)'} (--bras={args.bras})"
          f" | taille {'ACTIVÉE' if utiliser_taille else 'désactivée'} (--taille={args.taille})")

    utiliser_jambes = args.jambes == "on"

    if not utiliser_bras and not utiliser_taille and not utiliser_jambes:
        print("  ⚠ --bras=off et taille désactivée : rien à jouer, le robot ne bougerait pas.")
        return 1

    if args.dry_run:
        print("  --dry-run : rien n'a été envoyé au robot.")
        return 0

    segments = " + ".join(s for s, actif in
                          (("BRAS", utiliser_bras), ("TAILLE", utiliser_taille),
                           ("JAMBES", utiliser_jambes)) if actif)

    if utiliser_jambes:
        print(f"\n  ⚠⚠ CORPS ENTIER : {segments}. Sport mode quitté, AUCUN équilibre embarqué — "
              f"le robot doit rester suspendu/sur stand pendant toute la lecture. "
              f"Ctrl-C pour interrompre (retour à la pose de départ, gardée rigide).")
        jouer_corps_entier(q, fps, args.ramp, args.maintien, args.kp_epaule, args.kd_epaule,
                            utiliser_taille, args.kp_taille, args.kd_taille, utiliser_bras,
                            args.kp_jambes, args.kd_jambes)
    else:
        print(f"\n  ⚠ le robot va bouger : {segments}. Ctrl-C pour interrompre (restitution douce).")
        jouer(q, fps, args.ramp, args.maintien, args.kp_epaule, args.kd_epaule,
              utiliser_taille, args.kp_taille, args.kd_taille, utiliser_bras)
    return 0


if __name__ == "__main__":
    sys.exit(main())
