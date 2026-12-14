# Pinces : service de la Thor

Copie de `~/pince/pince_service.py`, qui tourne sur la Jetson Thor (192.168.123.166). Le service systemd utilisateur `g1-pince` le lance au démarrage.

Les pinces (servos MG996R) sont pilotées par un Arduino UNO R4 branché en USB sur la Thor. Ce service est le seul programme qui ouvre le port série.

Le sketch Arduino (`~/pince/pince_g1_serrage.ino`) n'est pas modifié : il ne connaît que la bascule (`g` / `d`). Pour que l'app puisse demander un état précis, le service retient l'état renvoyé par chaque bascule :

| Route | Effet |
|---|---|
| `GET /pince/gauche`, `/pince/droite` | bascule (téléopération Quest, inchangé) |
| `GET /pince/<main>/ouvrir`, `/pince/<main>/fermer` | met la pince dans l'état voulu |
| `GET /pinces` | état connu des deux pinces, sans bouger : `G OPEN D UNKNOWN` |
| `GET /etat` | `ok <port>` si l'Arduino est présent |

Pour `ouvrir` et `fermer`, le nombre de bascules dépend de ce que le service sait :
- état déjà bon : aucun mouvement ;
- état connu mais différent : une bascule ;
- état inconnu, juste après le lancement du service : une bascule, puis une seconde si la réponse n'est pas l'état voulu.

Après un redémarrage du service, la première commande peut donc ouvrir puis refermer une pince déjà fermée.

Côté Orin, `server.py` relaie ces routes : `GET /pinces` et `POST /pinces/{gauche|droite}/{ouvrir|fermer}`. L'adresse se règle avec `G1_PINCE_URL`. L'app les utilise dans le volet Pince de l'écran Mains : ON = serrée, OFF = ouverte.
