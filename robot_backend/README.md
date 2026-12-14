# Serveur du robot (copie)

Copie du code qui tourne sur le Jetson Orin NX du G1, récupérée le 2026-12-14 sans modification.

- `./` : `~/g1_controller_backend/robot_backend` sur le robot (serveur FastAPI de l'app, port 8090)
- `g1_motions_validated/` : scripts de `~/g1_motions_validated` (`play_motion.py`, contrôle des mains). Les fichiers de mouvements (.pkl, .npz) ne sont pas copiés.

Non copiés : `g1_model/` (modèle MuJoCo du G1, 61 Mo) et `preview_cache/` (vidéos d'aperçu générées).

Le serveur contient encore la marche (`walk_control.py`) et les actions de locomotion (`sdk_actions.py`). L'app ne les utilise plus. Le 2026-12-14, `play_motion.py` a été réduit aux bras seuls (jambes et taille retirées), ici et sur le robot ; l'aperçu 3D suit la même règle.
