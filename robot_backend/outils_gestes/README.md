# Outils gestes

Deux scripts pour préparer et contrôler les gestes de bras joués par `play_motion.py`.

## retarget_bras_mocap.py

Convertit un fichier mocap brut (liste de frames `{os: [position, rotation]}`, squelette Mixamo, comme dans `video2robt/`) en fichier GMR `dof_pos (N, 29)` lisible par `play_motion.py`.

L'IK porte uniquement sur les 14 DoF des bras, en position :
- coude, poignet et main suivent les directions humaines, ramenées aux longueurs du G1 ;
- bras gardés à au moins 4 cm du torse et de l'autre bras ;
- jambes et taille à zéro, puisqu'elles ne sont jamais pilotées.

```bash
python retarget_bras_mocap.py "Salute.pkl" "Salute_gmr.pkl" 30 --xml chemin/g1_mocap_29dof.xml
```

`--lissage 9` lisse davantage quand l'évitement de collision crée un à-coup. C'est le réglage utilisé pour Arm Stretching.

## verifier_gestes.py

Passe en revue tous les `.pkl` d'un dossier de gestes, une catégorie par sous-dossier comme dans `server.py`. Il les évalue comme le robot les joue : bras seuls, jambes et taille au contrôleur d'équilibre.

```bash
python verifier_gestes.py chemin/g1_motions_validated verification --xml chemin/g1_mocap_29dof.xml
```

Il produit `verification/RAPPORT.md`, un tableau trié du plus grave au plus sûr :
- lisibilité du fichier ;
- vitesse maximale des bras ;
- distance minimale entre bras, torse et jambes ;
- dépassement des butées ;
- amplitude ignorée côté jambes et taille.

Pour chaque geste, il produit aussi une planche `verification/planches/<catégorie>/<geste>.png` : le G1 à 5 instants, et au-dessus la source mocap quand elle existe.

## Modèle

Les deux scripts utilisent le modèle `g1_mocap_29dof.xml` et ses meshes, fournis par GMR dans `assets/unitree_g1`. Ils ne sont pas copiés ici à cause de leur taille. Dépendances : `mujoco`, `numpy`, `matplotlib`.

## documenter_apercus.py

Produit `../apercus/`, la documentation des aperçus 3D de l'app.

Pour chaque geste affiché, il fait une planche avec les 4 caméras (face, trois quarts, profil, dessus) à 5 instants. Il contrôle aussi les vidéos :
- les 4 vidéos existent ;
- leur durée est juste ;
- l'image n'est pas vide ;
- les bras bougent.

L'index `apercus/README.md` reprend aussi le statut de `verification/RAPPORT.md`.

```bash
python documenter_apercus.py dossier_videos chemin/g1_motions_validated liste.txt ../apercus verification/RAPPORT.md
```

Les vidéos viennent de `render_gesture_video.py`, nommées comme dans `preview_cache/` : `<catégorie>__<geste>__<caméra>.mp4`.

## exporter_apercus.py

Ajoute à `../apercus/` deux éléments par geste :
- `videos/<catégorie>/<geste>.mov` : une vidéo légère avec les 4 vues d'aperçu en mosaïque 2×2, en 480×640, 12 images/s, H.264 très compressé. Le tout pèse environ 8 Mo pour 111 gestes, contre 164 Mo pour les vidéos d'origine.
- `poses_ik/<catégorie>/<geste>.png` : 5 instants du geste. En haut, le squelette vu de face : la source mocap quand elle existe (fichiers `_gmr` convertis depuis `mocap_brut/`), sinon le G1 calculé par cinématique directe. En bas, le G1 dans l'aperçu MuJoCo (vue de face) au même instant.

```bash
python exporter_apercus.py dossier_videos_mp4 chemin/g1_motions_validated liste.txt ../apercus --xml ../g1_model_rh56/g1_29dof_inspire_rh56.xml
```

Lancer `documenter_apercus.py` ensuite pour remettre les liens à jour dans l'index.
