"""
gestes_defaut.py — Reconstruit gestes_mains.pkl avec des poses estimées.

⚠️ CES VALEURS SONT DES ESTIMATIONS, pas des poses mesurées. Elles sont déduites de
l'anatomie des 6 DOF et de deux états réellement relevés sur le robot le 2026-08-05 :
    main fermée  = [1871, 1875, 1895, 1881, 1739, 1575]
    main ouverte = [  73,   92,   74,   95,  244,   50]
À corriger geste par geste : ouvrir hand_web.py, former la main correctement (mode
SOUPLE), puis « 📸 Capturer le geste » avec LE MÊME NOM — la capture écrase l'estimation.

Lancement :
    python3 gestes_defaut.py            # écrit gestes_mains.pkl (refuse d'écraser)
    python3 gestes_defaut.py --force    # écrase un fichier existant

ORDRE DES 6 DOF : [pinky, ring, middle, index, thumb_bend, thumb_rot]
    doigts      0 = tendu, 2000 = replié
    thumb_bend  0 = pouce tendu, 2000 = pouce replié
    thumb_rot   0 = pouce écarté (sur le côté), ~1600 = pouce ramené en travers de la paume
"""

import os
import sys
import argparse
from datetime import datetime

import hand_control as hc

PLIE, TENDU = 1900, 0          # doigts
P_PLIE, P_TENDU = 1750, 0      # pouce, flexion
P_TRAVERS, P_ECARTE = 1600, 0  # pouce, rotation

# nom -> ([pinky, ring, middle, index, thumb_bend, thumb_rot], commentaire)
GESTES = {
    "ouverte100":         ([TENDU, TENDU, TENDU, TENDU, P_TENDU, P_ECARTE],
                           "main grande ouverte, doigts écartés"),
    "ouverte70":          ([600, 600, 600, 600, 520, 150],
                           "30 % de fermeture sur toute la main"),
    "ouverte30":          ([1400, 1400, 1400, 1400, 1220, 350],
                           "70 % de fermeture sur toute la main"),
    "fermé":              ([PLIE, PLIE, PLIE, PLIE, P_PLIE, P_TRAVERS],
                           "poing fermé, pouce rabattu (valeurs mesurées)"),
    "fermé_pouce_lever":  ([PLIE, PLIE, PLIE, PLIE, P_TENDU, P_ECARTE],
                           "pouce en l'air : poing + pouce tendu et écarté"),
    "pointe":             ([PLIE, PLIE, PLIE, TENDU, P_PLIE, P_TRAVERS],
                           "index tendu seul"),
    "en_v":               ([PLIE, PLIE, TENDU, TENDU, P_PLIE, P_TRAVERS],
                           "V / paix : index + majeur tendus"),
    "insulte":            ([PLIE, PLIE, TENDU, PLIE, P_PLIE, P_TRAVERS],
                           "majeur tendu seul"),
    "telephone":          ([TENDU, PLIE, PLIE, PLIE, P_TENDU, P_ECARTE],
                           "combiné : pouce + auriculaire tendus"),
    "spiderman":          ([TENDU, PLIE, PLIE, TENDU, P_TENDU, P_ECARTE],
                           "auriculaire + index + pouce tendus"),
    "karate":             ([TENDU, TENDU, TENDU, TENDU, P_TENDU, P_TRAVERS],
                           "main plate, pouce collé le long de la paume"),
    "pince":              ([PLIE, PLIE, PLIE, 900, 900, 1400],
                           "pouce et index en opposition, les 3 autres repliés"),
    "puit":               ([900, 900, 900, 900, 700, 1200],
                           "main en coupe, doigts à demi refermés — NOM AMBIGU, à revoir"),
}


def construire():
    """Même pose pour les deux mains : les DOF sont relatifs à chaque main."""
    return {nom: {"right": list(pos), "left": list(pos)} for nom, (pos, _) in GESTES.items()}


def main():
    ap = argparse.ArgumentParser(description="Reconstruit gestes_mains.pkl (poses estimées)")
    ap.add_argument("--force", action="store_true", help="écrase un fichier existant")
    ap.add_argument("--fichier", default=hc.FICHIER_GESTES)
    args = ap.parse_args()

    if os.path.exists(args.fichier) and not args.force:
        print(f"{args.fichier} existe déjà — relance avec --force pour l'écraser.",
              file=sys.stderr)
        return 1

    hc.sauvegarder(args.fichier, {
        "date": datetime.now().isoformat(timespec="seconds"),
        "finger_order": hc.FINGER_NAMES,
        "position_range": "0-2000, 0=ouvert 2000=fermé",
        "hand_ip_mapping": dict(hc.HAND_IPS),
        "hand_ip_mapping_verified": True,
        "source": "estimations gestes_defaut.py — À VALIDER main par main",
        "gestes": construire(),
    })

    print(f"{len(GESTES)} gestes écrits dans {os.path.abspath(args.fichier)}\n")
    for nom, (pos, note) in GESTES.items():
        print(f"  {nom:<18} {str(pos):<34} {note}")
    print("\nCe sont des ESTIMATIONS. Corrige-les dans hand_web.py en recapturant "
          "sous le même nom.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
