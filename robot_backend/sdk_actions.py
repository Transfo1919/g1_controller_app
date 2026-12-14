"""
sdk_actions.py — Déclenche une action prédéfinie du SDK Unitree via
LocoClient (damp, stand up/down, wave hand, shake hand...).

    python3.8 sdk_actions.py wave_hand
    python3.8 sdk_actions.py shake_hand

⚠ FIABILITÉ NON GARANTIE pour wave_hand/wave_hand_turn/shake_hand : une
issue GitHub ouverte (unitreerobotics/unitree_sdk2_python#42) signale que
ces actions précises ne se déclenchent pas via SDK sur certains firmwares
(fonctionnent seulement depuis la télécommande physique). Les autres
actions (damp, stand up/down, low/high stand, zero torque) sont plus
basiques et documentées comme fonctionnant via SDK.
"""
import argparse
import sys
import time

# nom exposé à l'app -> (méthode LocoClient, arguments, délai après appel en s)
ACTIONS = {
    "damp": ("Damp", (), 0),
    "squat_to_standup": ("Squat2StandUp", (), 0),
    "standup_to_squat": ("StandUp2Squat", (), 0),
    "low_stand": ("LowStand", (), 0),
    "high_stand": ("HighStand", (), 0),
    "zero_torque": ("ZeroTorque", (), 0),
    "wave_hand": ("WaveHand", (), 0),
    "wave_hand_turn": ("WaveHand", (True,), 0),
    "shake_hand": ("ShakeHand", (), 0),  # l'exemple officiel l'appelle 2x avec 3s d'écart (début/fin)
    "lie_to_standup": ("Lie2StandUp", (), 0),  # ⚠ robot doit être à plat sur le dos, sol dur et plat
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=sorted(ACTIONS.keys()))
    ap.add_argument("--interface", default="eth0")
    args = ap.parse_args()

    from unitree_sdk2py.core.channel import ChannelFactoryInitialize
    from unitree_sdk2py.g1.loco.g1_loco_client import LocoClient

    ChannelFactoryInitialize(0, args.interface)
    client = LocoClient()
    client.SetTimeout(10.0)
    client.Init()

    method_name, call_args, _ = ACTIONS[args.action]
    method = getattr(client, method_name)

    try:
        if args.action == "shake_hand":
            # Reproduit exactement le pattern de l'exemple officiel Unitree :
            # un appel démarre le geste, un second (3s après) le termine.
            method(*call_args)
            time.sleep(3)
            method(*call_args)
        else:
            method(*call_args)
    except KeyboardInterrupt:
        # Pas de "reset" nécessaire ici (contrairement à play_motion.py) :
        # ces actions sont des appels RPC ponctuels au FSM du robot, rien
        # n'est tenu en continu côté SDK — interrompre est déjà sûr en soi.
        print(f"[SDK ACTION] {args.action} interrompu")
        return 0

    print(f"{args.action} -> {method_name}{call_args} envoyé")
    return 0


if __name__ == "__main__":
    sys.exit(main())
