# Mains Inspire — pilotage, gestes, enregistrement

Contrôle Modbus TCP direct des deux mains Inspire du G1, sans passer par les ponts DDS.
Tout fonctionne sous `python3` (3.13) **et** `python3.8`.

## Lancer

```bash
cd ~/g1_motions_validated/mains
python3 hand_web.py                  # interface navigateur, port 8090
```

Puis depuis un navigateur du réseau : `http://192.168.123.164:8090` (Ethernet) ou
`http://192.168.0.128:8090` (Wi-Fi).

> Il n'y a **pas de session graphique** sur la Jetson (seul le greeter GDM tourne, les
> sessions `unitree` sont en SSH sans `DISPLAY`). C'est pourquoi l'interface est web.
> `hand_gui.py` (tkinter) n'est utilisable qu'en `ssh -X` ou sur l'écran du robot.

## Fichiers

| Fichier | Rôle |
|---|---|
| `hand_control.py` | Bibliothèque Modbus : registres, lecture/écriture, gestes, sauvegarde |
| `hand_worker.py` | Thread propriétaire d'une connexion Modbus, partagé par les 2 interfaces |
| `hand_web.py` | Interface navigateur (stdlib `http.server`, aucune dépendance) |
| `hand_gui.py` | Interface tkinter — nécessite un affichage |
| `gestes_defaut.py` | Régénère `gestes_mains.pkl` avec des poses estimées |
| `gestes_mains.pkl` | Les 13 gestes : `{nom: {right: [6], left: [6]}}` |
| `ancien/` | Scripts antérieurs, **mapping gauche/droite inversé, non corrigés** |
| `rebut/` | Enregistrements sans valeur (13 doublons identiques + logs de test) |

## Utiliser depuis du code

```python
import hand_control as hc

hc.appliquer_geste("fermé")               # séquencé, 2 s (défaut)
hc.appliquer_geste("pince", delai=1.0)    # décalage plus court
hc.appliquer_geste("ouverte100", delai=0) # tout d'un coup
hc.charger_gestes()                       # {nom: {right: [...], left: [...]}}
```

`appliquer_geste()` rouvre les connexions à chaque appel (~50 ms par main). Pour
enchaîner, garder deux `InspireHand` ouvertes et appeler `set_positions()`.

## Ce qu'il faut savoir (durement acquis)

**Mapping gauche/droite — vérifié physiquement le 2026-08-05 :**
`droite = .211`, `gauche = .210`. Les exemples du SDK constructeur se contredisent ; ce
sont les drivers *double* main qui ont raison. Aucun registre ne distingue les deux mains
(blocs de config identiques bit à bit), seule l'observation physique tranche.
Les scripts de `ancien/` portent encore l'ancien mapping inversé — les corriger demande
aussi de renommer leurs fichiers de poses, sinon leurs gestes cassent.

**Angle et position vont en sens INVERSE.**
Position : `0 = ouvert`, `2000 = fermé`. Angle : `1000 = ouvert`, `0 = fermé`.
Relation monotone décroissante mais pas affine — ne pas convertir par formule.

**Séquençage pouce/doigts obligatoire.**
Le pouce et les doigts se disputent le volume au-dessus de la paume. Envoyer les 6
consignes d'un coup fait buter l'index contre le pouce (mesuré : index bloqué à 1257
pour une cible à 1900, à 566 g de poussée). `sequencer()` décide du sens tout seul :
fermeture → doigts d'abord, pouce 2 s après ; ouverture → pouce d'abord, doigts après.
Compter **~2 s de stabilisation** après la 2ᵉ étape, soit ~4 s au total.

**Butées mécaniques.** Un doigt commandé à 0 s'arrête vers 74-129, le pouce en flexion
vers 245, un doigt commandé à 2000 s'arrête vers 1870-1894. Ce ne sont pas des échecs.

**Lecture aberrante après redémarrage d'une main.** Le `POS_ACT` d'un DOF jamais commandé
depuis le reset peut renvoyer n'importe quoi (constaté : auriculaire droit figé à 7931,
registre d'erreur à 0, `POS_SET` à sa valeur par défaut 500). La valeur redevient correcte
dès que l'actionneur est commandé une fois. `positions_hors_plage()` filtre ça avant
qu'une lecture ne devienne une consigne.

**pymodbus : deux versions sur cette machine.** `python3` a 3.13 (kwarg `device_id`),
`python3.8` a 3.6.9 (kwarg `slave`). `hand_control.py` détecte via `inspect.signature()`.
Ne pas coder l'un en dur.

**ERROR (1606) et TEMP (1618) se lisent en `count=3`, pas 6** — champs « 6 octets », pas
« 6 short ».

**Thermique.** En poing fermé, le pouce pousse en permanence à ~510 g contre les doigts
repliés : c'est du couple sans mouvement. Les mains sont montées à 50 °C après une série
de gestes. Revenir sur `ouverte100` entre deux séquences.

## État des 13 gestes

Validés sur le robot (atteints, sans blocage) : `ouverte100`, `ouverte70`, `ouverte30`,
`fermé`, `fermé_pouce_lever`, `pointe`, `en_v`, `insulte`, `telephone`, `spiderman`,
`karate`.

**Non validés : `pince` et `puit`** — estimations, jamais exécutées. `puit` a en plus un
nom ambigu (interprété comme une main en coupe).

Les valeurs viennent de `gestes_defaut.py` et sont des **estimations**, sauf `fermé` et
`ouverte100` dont les valeurs sont mesurées. Pour corriger un geste : le former à la main
en mode SOUPLE dans l'interface, puis « 📸 Capturer le geste » avec le même nom.
