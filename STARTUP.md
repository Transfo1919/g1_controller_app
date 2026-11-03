# Démarrage après reboot du G1

Procédure complète, dans l'ordre, à chaque fois que le robot (ou ton PC) redémarre.

## 1. Attendre le robot

Laisse le G1 finir son démarrage (1-2 min) avant de te connecter.

## 2. PC → Jetson : SSH + tunnel (une seule commande, un seul terminal)

```powershell
ssh -p 2222 -L 8090:localhost:8090 unitree@192.168.1.171
```

Laisse cette fenêtre ouverte tout le long de la session — c'est elle qui fait le pont réseau entre ton PC et le robot (`192.168.1.171` en direct ne marche pas depuis ce PC, voir diagnostic réseau précédent).

## 3. Dans cette même session SSH : activer l'environnement et lancer le backend

```bash
cd ~/g1_controller_backend/robot_backend
source /home/unitree/g1_virtual_tablet/.venv/bin/activate
export G1_GESTURES_ROOT=/home/unitree/g1_motions_validated
uvicorn server:app --host 0.0.0.0 --port 8090
```

Vérifie que le prompt affiche bien `(.venv) (base)` avant de lancer `uvicorn` — sinon `fastapi` ne sera pas trouvé.

Tu dois voir `Uvicorn running on http://0.0.0.0:8090`. Laisse tourner, ne ferme pas.

Les caméras (UGREEN + RealSense) sont incluses directement dans ce backend (`simple_camera.py`) — pas besoin de lancer `vision_server.py` séparément pour juste les voir. `vision_server.py` reste disponible à part si tu as besoin de la détection YOLO/QR un jour, mais ce n'est plus nécessaire pour l'onglet Marche de l'app.

## 4. PC : vérifier que tout répond

Dans Chrome :
```
http://localhost:8090/health
```
Doit répondre `{"status":"ok",...}`.

## 5. PC : lancer l'app Flutter

Dans VS Code, terminal du projet `g1_controller_app` :
```powershell
flutter run -d chrome
```

Dans l'app : IP = `localhost`, port `8090` (déjà par défaut), clique "Se connecter".

---

## Récap ultra-rapide (copier-coller, une fois le robot allumé)

**Terminal unique (PC) :**
```powershell
ssh -p 2222 -L 8090:localhost:8090 unitree@192.168.1.171
```
puis dans cette session :
```bash
cd ~/g1_controller_backend/robot_backend
source /home/unitree/g1_virtual_tablet/.venv/bin/activate
export G1_GESTURES_ROOT=/home/unitree/g1_motions_validated
uvicorn server:app --host 0.0.0.0 --port 8090
```

**Terminal 2 (VS Code, PC) :**
```powershell
flutter run -d chrome
```
→ IP `localhost`, port `8090`, Se connecter.

Caméras incluses automatiquement (`simple_camera.py`) — rien à lancer en plus.

## Pièges connus

- **`ModuleNotFoundError: No module named 'fastapi'`** → tu as oublié `source .../g1_virtual_tablet/.venv/bin/activate` avant `uvicorn`. Le prompt doit afficher `(.venv)`.
- **Ctrl+C qui ne marche pas dans un terminal** → du texte est probablement sélectionné (Ctrl+C fait "copier" au lieu d'interrompre). Clique dans une zone vide du terminal d'abord.
- **`localhost:8090/health` → ERR_CONNECTION_REFUSED** → le tunnel SSH (étape 2) n'est plus actif, ou le serveur (étape 3) ne tourne plus. Vérifie les deux.
- **Deux commandes collées sur une seule ligne** → toujours les exécuter une par une, Entrée après chacune.
