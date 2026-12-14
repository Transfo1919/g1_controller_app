# g1_motions_validated — contexte pour Claude

Ce dossier contient les scripts qui rejouent des mouvements GMR retargetés (.pkl) sur
le G1 réel. `play_motion.py` est lancé par `robot_backend/server.py` (autre PC, couche
API), qui vit dans `g1_controller_backend`. Modifications faites le 2026-08-18 depuis
cet autre PC, à connaître avant de continuer ce projet ici :

## Nouveau : lecture corps entier avec jambes (`--jambes=on`)

Avant, `play_motion.py` ne pilotait QUE bras (+taille optionnelle) via `rt/arm_sdk`,
jambes toujours laissées au contrôleur d'équilibre embarqué (sport mode gardé). Une
nouvelle option `--jambes=on` a été ajoutée pour piloter aussi les jambes :

- Elle sort complètement du sport mode (`MotionSwitcherClient.ReleaseMode()`) et publie
  TOUT le corps directement sur `rt/lowcmd` (topic "debug", plus `rt/arm_sdk`) —
  `G1_29_ArmController(motion_mode=False)`.
- **Aucun contrôleur d'équilibre dans ce mode.** Exige `--confirme-suspendu` (sauf
  `--dry-run`) : le robot DOIT être suspendu/sur stand, hors sol, pendant toute la
  lecture, sinon il tombe.
- Nouvelle fonction `jouer_corps_entier()` dans `play_motion.py` : rampe douce
  jambes+bras+taille vers la 1re frame, lecture, puis à la fin (ou Ctrl-C) retour en
  douceur à la pose de départ **maintenue rigide** — pas de relâchement des gains à
  zéro comme `release_arms()` le fait pour les bras en mode arm_sdk, puisqu'il n'y a
  plus de contrôleur pour rattraper les jambes après.
- `--kp-jambes`/`--kd-jambes` optionnels (défaut hérité du contrôleur : 300/3, comme
  les autres articulations "fortes").

**Pas encore testé sur le robot réel** (fait depuis un PC sans le SDK/python3.8/robot
connecté) — seulement vérifié à la compilation (`py_compile`). À valider ici, dans
l'ordre :
1. `python3.8 play_motion.py <fichier> --dry-run --jambes=on` — vérifie que l'analyse
   passe (affiche bien l'amplitude jambes).
2. **Robot suspendu/sur stand, hors sol.** `python3.8 play_motion.py <fichier> --jambes=on --confirme-suspendu`
   sur un mouvement à faible amplitude jambes d'abord.
3. Vérifier qu'après lecture le robot tient bien la pose de départ rigidement (pas de
   dérive/oscillation), puis repasser en sport mode/debout depuis l'app/manette avant
   de redescendre le robot du stand — le script ne le fait pas automatiquement.

## Autres changements (côté `g1_controller_backend`, PC API/preview)

Pas dans ce dossier mais utile à savoir si vous touchez au pipeline de preview vidéo :

- `render_gesture_video.py` : le preset caméra `"face"` montrait le dos du robot
  (`azimuth: 180`) — corrigé à `azimuth: 0`.
- `server.py` : le cache de preview (`_preview_cache_path`) ne dépendait que de
  `category/filename/camera`, jamais des valeurs réelles des presets — modifier
  `CAMERA_PRESETS` dans `render_gesture_video.py` ne changeait donc jamais rien tant
  que l'ancien `.mp4` restait en cache. Corrigé en ajoutant une empreinte basée sur le
  mtime de `render_gesture_video.py` dans le nom de fichier du cache.
