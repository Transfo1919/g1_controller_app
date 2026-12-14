# G1 Controller (Flutter)

App mobile de contrôle **des bras et des mains** du robot Unitree G1 EDU, en
4 écrans : Dashboard, Gestes, Mains, Programmes. Les jambes et la marche ne
sont pas pilotées par l'app : elles restent au contrôleur d'équilibre embarqué
du robot. Design sombre "panneau de contrôle robotique" : voir
`lib/theme/app_theme.dart` pour les tokens.

## État actuel

- **Couche 3 (cette app)** : terminée pour un premier passage — UI complète,
  mode démo intégré (données simulées, pas besoin de robot pour tester
  l'interface).
- **Couche 2 (API custom sur le robot)** : pas encore écrite. Le contrat
  attendu par l'app est documenté dans `lib/services/g1_api_service.dart`
  (WebSocket `ws://<ip>:8080/ws` pour l'état + les commandes, endpoint REST
  `/gestures` à ajouter pour la bibliothèque).
- **Couche 1 (contrôleur bas niveau)** : à baser sur TWIST2 (29 DoF, compatible
  G1 EDU + Dex3-1), pas TWIST (23 DoF).

## Lancer en mode démo (sans robot)

```bash
flutter pub get
flutter run
```
Au démarrage, appuie sur **"Mode démo (sans robot)"** — l'app tourne avec des
données simulées (batterie qui descend, températures articulaires, 4 gestes
d'exemple).

## Générer l'APK

```bash
flutter build apk --release
```
L'APK se trouve ensuite dans `build/app/outputs/flutter-apk/app-release.apk`.

## Bibliothèque de gestes — convention de dossiers (côté robot)

```
gestures/
  bras/              ← seule catégorie exposée dans l'app mobile
    wave_01.pkl
    victory_pose.pkl
    point_dir_01.pkl
  corps_entier/       ← existe sur le robot, jamais transféré à l'app
  jambes/
  ...
```
`victory_pose.pkl` (uploadé) a été inspecté : `robot_type: unitree_g1`,
`dof_pos` shape `(256, 29)` — 29 DoF, compatible G1 EDU/TWIST2 —, 49 fps,
soit ~5.2s de mouvement. Un exemple de placement est dans
`robot_gestures_example/bras/victory_pose.pkl` de ce projet.

L'endpoint `GET /gestures?category=bras` (Couche 2, à écrire) doit lister
uniquement le contenu de ce sous-dossier.

## Backend Couche 2 — maintenant fonctionnel pour les gestes

`robot_backend/server.py` (FastAPI) implémente réellement
`GET /gestures?category=bras` : il scanne `gestures/bras/*.pkl` sur le
disque du robot et lit la durée exacte (fps/num_frames) dans chaque fichier.
Plus de données de démo pour cet écran — l'app affiche ce qui est vraiment
sur le robot.

Le WebSocket `/ws` (état temps réel, marche, rejeu de geste, arrêt
d'urgence) est encore un **stub** — état minimal renvoyé pour que la
connexion fonctionne bout-en-bout, mais aucune commande n'agit encore
réellement sur le robot. Priorité suivante : brancher `emergency_stop` sur
une vraie coupure avant tout autre câblage.

### Lancer le backend sur le Jetson (PC de développement embarqué)

```bash
# Sur le Jetson, via SSH (ex: ssh -p 2222 unitree@<ip>)
cd robot_backend
pip install -r requirements.txt
export G1_GESTURES_ROOT=/home/unitree/gestures   # adapte à ton chemin réel
uvicorn server:app --host 0.0.0.0 --port 8080
```

Puis dépose tes `.pkl` dans `~/gestures/bras/` sur le robot (voir
`robot_gestures_example/bras/victory_pose.pkl` dans ce projet pour la
convention de nommage).

Dans l'app, connecte-toi avec l'IP du Jetson et laisse le port par défaut
(8080) — c'est différent du port SSH (2222 dans ton cas).

## Prochaine étape suggérée

Écrire la Couche 2 (serveur FastAPI/WebSocket sur le PC embarqué du G1,
192.168.123.164) qui :
1. expose l'état robot en WebSocket (`type: "state"`) au format attendu par
   `RobotState.fromJson` (voir `lib/models/robot_state.dart`),
2. reçoit les commandes `walk`, `play_gesture`, `emergency_stop`, etc.,
3. déclenche le rejeu des `.pkl` via le pipeline TWIST2 basse-couche,
4. expose `GET /gestures` listant les `.pkl` disponibles avec leurs
   métadonnées (voir `lib/models/gesture.dart`).
