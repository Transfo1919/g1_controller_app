"""
walk_control.py — Envoie une consigne de vitesse au G1 via LocoClient
(haut niveau RPC, sport mode gardé — le contrôleur d'équilibre embarqué
gère les jambes, comme play_motion.py qui ne les touche jamais).

    python3.8 walk_control.py --forward 0.3 --lateral 0 --rotation 0
    python3.8 walk_control.py --stop

Le script envoie UNE consigne puis se termine (Move() est un appel RPC,
pas une boucle bloquante à maintenir ouverte) — appelé à chaque changement
de direction depuis l'app, pas en continu.

⚠ LIMITES DE SÉCURITÉ VOLONTAIREMENT BASSES pour les premiers tests réels
(bien en dessous du max SDK documenté : vx ±1.0, vy ±0.5, vyaw ±1.0).
Augmente MAX_VX/MAX_VY/MAX_VYAW une fois la marche validée sans souci.
"""
import argparse
import sys

MAX_VX = 0.3      # m/s avant/arrière (max SDK documenté : 1.0)
MAX_VY = 0.2       # m/s latéral (max SDK documenté : 0.5)
MAX_VYAW = 0.3     # rad/s rotation (max SDK documenté : 1.0)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def main():
    ap = argparse.ArgumentParser(description="Envoie une consigne de vitesse au G1 (LocoClient)")
    ap.add_argument("--forward", type=float, default=0.0, help="vx normalisé, -1..1")
    ap.add_argument("--lateral", type=float, default=0.0, help="vy normalisé, -1..1")
    ap.add_argument("--rotation", type=float, default=0.0, help="vyaw normalisé, -1..1")
    ap.add_argument("--stop", action="store_true", help="équivalent à tout à 0")
    ap.add_argument("--interface", default="eth0")
    args = ap.parse_args()

    from unitree_sdk2py.core.channel import ChannelFactoryInitialize
    from unitree_sdk2py.g1.loco.g1_loco_client import LocoClient

    ChannelFactoryInitialize(0, args.interface)
    client = LocoClient()
    client.SetTimeout(10.0)
    client.Init()

    if args.stop:
        client.Move(0.0, 0.0, 0.0)
        print("stop")
        return 0

    # Les valeurs reçues de l'app sont déjà dans -1..1 (normalisées) ; on
    # les met à l'échelle réelle ET on clamp deux fois (ici + dans le
    # calcul) par sécurité, même si l'app envoie déjà des valeurs saines.
    vx = _clamp(args.forward, -1.0, 1.0) * MAX_VX
    vy = _clamp(args.lateral, -1.0, 1.0) * MAX_VY
    vyaw = _clamp(args.rotation, -1.0, 1.0) * MAX_VYAW

    client.Move(vx, vy, vyaw)
    print(f"move vx={vx:.2f} vy={vy:.2f} vyaw={vyaw:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
