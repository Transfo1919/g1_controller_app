"""
arm_action_gestures.py — Déclenche un geste haut niveau prédéfini via
G1ArmActionClient.ExecuteAction(id) — salutations, câlin, tope-là, bisous,
cœur, etc. Classe SDK officielle Unitree, distincte de LocoClient (voir
unitree_sdk2py/g1/arm/g1_arm_action_client.py).

Codes ACTION_MAP repris tels quels de ton propre script existant (déjà
vérifiés par toi sur le robot réel) — je n'en invente aucun.

    python3.8 arm_action_gestures.py saluer
    python3.8 arm_action_gestures.py mains_levees   # bloque jusqu'à --release ou 60s

Cas particulier 'mains_levees' : geste interactif qui maintient la pose
tant qu'un fichier sentinelle n'apparaît pas (déclenché par la commande
WS "release_arm_gesture" côté app) ou jusqu'à 60s. Le processus reste
actif tout ce temps — c'est voulu, pas un bug.
"""
import argparse
import os
import sys
import time

ACTION_MAP = {
    'saluer': 25,
    'serrer_main': 27,
    'tope_la': 18,
    'calin': 19,
    'grande_salutation': 26,
    'applaudir': 17,
    'bisou_gauche': 12,
    'bisou_droit': 13,
    'bisou_deux_mains': 11,
    'coeur': 20,
    'coeur_droit': 21,
    'mains_levees': 15,
    'main_droite_levee': 23,
    'rayons_x': 24,
    'refus': 22,
}
RESET_CODE = 99
RELEASE_SENTINEL = "/tmp/g1_release_bras.flag"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("geste", choices=sorted(ACTION_MAP.keys()))
    ap.add_argument("--interface", default="eth0")
    args = ap.parse_args()

    from unitree_sdk2py.core.channel import ChannelFactoryInitialize
    from unitree_sdk2py.g1.arm.g1_arm_action_client import G1ArmActionClient

    ChannelFactoryInitialize(0, args.interface)
    client = G1ArmActionClient()
    client.SetTimeout(10.0)
    client.Init()

    code = ACTION_MAP[args.geste]
    print(f"[GESTE] {args.geste} -> code {code}")

    # Repris tel quel : au cas où un fichier sentinelle traînerait d'un
    # essai précédent interrompu, on le nettoie avant de commencer.
    if os.path.exists(RELEASE_SENTINEL):
        os.remove(RELEASE_SENTINEL)

    try:
        client.ExecuteAction(code)
        if args.geste == "mains_levees":
            print("[GESTE] mains_levees — en attente de release_arm_gesture (max 60s)...")
            waited = 0.0
            while waited < 60.0:
                if os.path.exists(RELEASE_SENTINEL):
                    os.remove(RELEASE_SENTINEL)
                    break
                time.sleep(0.2)
                waited += 0.2
        else:
            time.sleep(2)
    except KeyboardInterrupt:
        print("[GESTE] interruption — reset quand même envoyé avant de sortir")
    except Exception as e:
        print(f"[GESTE] erreur : {e}")
    finally:
        # TOUJOURS envoyer le reset, même en cas d'interruption ou
        # d'erreur pendant l'attente — sinon le bras reste figé dans la
        # pose du geste. Erreur ignorée ici : si ça échoue aussi, il n'y a
        # plus rien à faire depuis ce script.
        try:
            client.ExecuteAction(RESET_CODE)
            print("[GESTE] terminé, reset envoyé")
        except Exception as e:
            print(f"[GESTE] échec du reset final : {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
