# Serveur du robot (copie)

Copie du code qui tourne sur le Jetson Orin NX du G1, récupérée le 2026-12-14 sans modification.

- `./` : `~/g1_controller_backend/robot_backend` sur le robot (serveur FastAPI de l'app, port 8090)
- `g1_motions_validated/` : scripts de `~/g1_motions_validated` (`play_motion.py`, contrôle des mains). Les fichiers de mouvements (.pkl, .npz) ne sont pas copiés.

Non copiés : `g1_model/` (modèle MuJoCo du G1, 61 Mo) et `preview_cache/` (vidéos d'aperçu générées).

Modèle de l'aperçu 3D (depuis le 2026-12-14) : `g1_model_rh56/g1_29dof_inspire_rh56.xml`, le G1 29 DoF avec les mains Inspire RH56DFTP du robot. Il est construit depuis l'URDF officiel `unitree_ros/robots/g1_description/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf` (base libre, pose `stand`, sol, lumière). Seul le XML est versionné : les meshes (45 Mo) viennent du même dossier `unitree_ros` et vont dans `g1_model_rh56/meshes/`. La cinématique des bras est identique à l'ancien modèle `g1_model/` (mains Dex3), qui reste sur le robot sans être utilisé.

Le dossier `apercus/` montre chaque aperçu de l'app, une planche par geste avec les 4 caméras, et en donne l'index. Il est produit par `outils_gestes/documenter_apercus.py`.

Le serveur contient encore la marche (`walk_control.py`) et les actions de locomotion (`sdk_actions.py`). L'app ne les utilise plus. Le 2026-12-14, `play_motion.py` a été réduit aux bras seuls (jambes et taille retirées), ici et sur le robot ; l'aperçu 3D suit la même règle.
