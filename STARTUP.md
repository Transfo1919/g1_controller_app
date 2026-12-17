# Démarrage du G1 avec l'app

Procédure à suivre après chaque démarrage du robot. L'app tourne sur le téléphone ; le PC ne sert qu'à lancer le serveur en SSH.

## Comment tout est relié

```
Téléphone (app)
   │  http / ws  192.168.1.171:8090
   ▼
Routeur Tenda du robot ── règle de redirection 8090 → 192.168.0.128:8090
   │
   ▼
Orin NX (192.168.0.128 en Wi-Fi, 192.168.123.164 en interne)
   server.py : API de l'app, port 8090 (lancé à la main)
   │  câble interne 192.168.123.x
   ▼
Thor (192.168.123.166)
   g1-cam-app : caméras, port 8620 (démarre tout seul)
   g1-pince   : pinces via l'Arduino en USB, port 8610 (démarre tout seul)
```

- `192.168.1.171` n'est pas le robot, c'est le **routeur Tenda**. Le Wi-Fi isole les appareils entre eux : on ne joint pas `192.168.0.128` directement, on passe toujours par le routeur.
- Le routeur a deux règles de redirection : `2222 → 192.168.0.128:22` (SSH) et `8090 → 192.168.0.128:8090` (app). Si l'Orin change d'adresse, les deux règles sont à corriger dans l'interface du routeur (`http://192.168.0.1`).
- Le port 8090 est réservé à l'app. Le service de l'agenda de Samy tourne sur **8091**.

## 1. Allumer le robot

Attendre 1 à 2 minutes que l'Orin et la Thor aient fini de démarrer.

## 2. Se connecter à l'Orin en SSH

```bash
ssh -p 2222 unitree@192.168.1.171
```

## 3. Lancer le serveur de l'app

```bash
cd ~/g1_controller_backend/robot_backend
nohup /home/unitree/g1_virtual_tablet/.venv/bin/uvicorn server:app --host 0.0.0.0 --port 8090 > /tmp/g1_api.log 2>&1 &
```

- `nohup ... &` : le serveur continue de tourner quand on ferme le SSH.
- Pas besoin d'activer le venv : la commande appelle directement son `uvicorn`.
- Les gestes sont lus dans `/home/unitree/g1_motions_validated` (valeur par défaut, à changer avec `G1_GESTURES_ROOT` si besoin).

Vérifier qu'il répond :

```bash
curl -s localhost:8090/health
```

Suivre le journal :

```bash
tail -f /tmp/g1_api.log
```

## 4. Ouvrir l'app sur le téléphone

Le téléphone doit être sur le Wi-Fi du routeur. Dans l'app : IP `192.168.1.171` (déjà proposée), puis **Se connecter**.

Si la liaison tombe (téléphone en veille, Wi-Fi qui décroche), l'app se grise puis se reconnecte toute seule en quelques secondes.

## Arrêter le serveur

```bash
pkill -f "uvicorn server:app"
```

## Vérifier la Thor

Les services de la Thor démarrent seuls. Pour les contrôler depuis l'Orin :

```bash
ssh thor 'systemctl --user is-active g1-cam-app g1-pince'
curl -s 192.168.123.166:8620/cameras   # caméras vues par la Thor
curl -s 192.168.123.166:8610/etat      # "ok ..." si l'Arduino des pinces répond
```

Les caméras ont des noms fixes (`ugreen`, `realsense`, `nez`, `main_gauche`, `main_droite`), détaillés dans `~/CAMERAS.md` sur la Thor. Sources des services : `robot_backend/thor/` (caméras) et `robot_backend/thor_pince/` (pinces).

L'agent vocal (`main.py`) ne démarre jamais tout seul : il se lance depuis la page **Programmes** de l'app, ou à la main en SSH.

## Pièges connus

| Symptôme | Cause | Que faire |
|---|---|---|
| `address already in use` au lancement | un serveur tourne déjà sur 8090 | `pkill -f "uvicorn server:app"`, puis relancer |
| L'app affiche `Connection refused` | serveur arrêté, ou règle 8090 absente du routeur | `curl localhost:8090/health` sur l'Orin ; sinon vérifier la règle du routeur |
| Pinces : erreur 503 | l'Arduino n'est pas branché sur la Thor | le brancher en USB sur la Thor ; `/etat` doit répondre `ok` |
| Caméra marquée « débranchée » | caméra ou hub USB débranché de la Thor | rebrancher ; après un changement de prise, relancer `bash ~/cameras/creer_liens.sh` sur la Thor |
| Image « camera deja utilisee » | la caméra est prise par un autre programme | le nez sert à `g1-visage`, la ugreen à `face_id` pendant que l'agent tourne |
| Aperçu vidéo « pas encore généré » | rendu MuJoCo jamais lancé pour ce geste | bouton **Générer l'aperçu** dans l'app, le rendu se fait sur l'Orin |
| `Connexion échouée à la main ...` dans le journal | mains Inspire RH56 absentes ou éteintes | sans effet sur le reste, les pinces les remplacent |

## Tester l'app sans robot

Sur un PC avec Flutter :

```bash
flutter run -d chrome
```

Puis **Mode démo (sans robot)** : données simulées, aucun réseau nécessaire.

Pour produire l'APK du téléphone :

```bash
flutter build apk --release
```

Il se trouve dans `build/app/outputs/flutter-apk/app-release.apk`.
