"""Documente les aperçus 3D de l'app : une planche par geste et un index.

Prend les vidéos d'aperçu (nommées comme dans preview_cache/ du serveur :
<catégorie>__<geste>__<caméra>.mp4), les contrôle, et écrit dans le dossier de sortie :
  planches/<catégorie>/<geste>.jpg   4 vues (face, trois quarts, profil, dessus) x 5 instants
  README.md                          index de tous les gestes, avec contrôles et lien vers la planche

Contrôles automatiques par vidéo :
  - la vidéo existe et se lit ;
  - son nombre d'images correspond à la durée du geste (rendu à 24 i/s) ;
  - l'image n'est pas vide (le robot est dans le champ) ;
  - les bras bougent (amplitude d'au moins 0,15 rad, sinon l'aperçu ne montre rien).

Usage :
    python documenter_apercus.py DOSSIER_VIDEOS DOSSIER_GESTES liste.txt DOSSIER_SORTIE [RAPPORT.md]
liste.txt : un chemin <catégorie>/<geste>.pkl par ligne (les gestes affichés par l'app).
RAPPORT.md (facultatif) : rapport de verifier_gestes.py, pour reprendre le statut de chaque geste.
"""
import pickle, sys
from pathlib import Path
import numpy as np
import imageio.v3 as iio
from PIL import Image, ImageDraw

CAMERAS = ["face", "trois_quarts", "profil", "dessus"]
FPS_RENDU = 24
W, H = 120, 160


def statuts_rapport(chemin):
    st = {}
    if chemin and Path(chemin).is_file():
        for l in open(chemin, encoding="utf-8"):
            c = [x.strip() for x in l.strip().strip("|").split("|")]
            if len(c) >= 3 and c[2] in ("OK", "ATTENTION", "COLLISION", "ILLISIBLE"):
                st[f"{c[0]}/{c[1]}"] = c[2]
    return st


def main():
    videos, gestes, liste, sortie = (Path(a) for a in sys.argv[1:5])
    rapport = statuts_rapport(sys.argv[5] if len(sys.argv) > 5 else None)
    noms = [l.strip().lstrip("./") for l in open(liste, encoding="utf-8") if l.strip().endswith(".pkl")]
    lignes = []
    for g in noms:
        cat, f = g.split("/", 1); stem = Path(f).stem
        d = pickle.load(open(gestes / g, "rb"))
        n = len(d["dof_pos"]); fps = float(d.get("fps", 30.0)); duree = n / fps
        attendu = len(range(0, n, max(1, round(fps / FPS_RENDU))))
        rangs, notes = [], []
        if np.ptp(np.asarray(d["dof_pos"])[:, 15:], axis=0).max() < 0.15:
            notes.append("bras quasi immobiles (amplitude < 0,15 rad)")
        for c in CAMERAS:
            v = videos / f"{cat}__{stem}__{c}.mp4"
            if not v.is_file():
                notes.append(f"{c} : vidéo absente"); rangs.append(np.zeros((H, 5 * W, 3), np.uint8)); continue
            fr = iio.imread(v)
            if abs(len(fr) - attendu) > 2:
                notes.append(f"{c} : {len(fr)} images au lieu de {attendu}")
            if fr[len(fr) // 2].std() < 10:
                notes.append(f"{c} : image vide")
            idx = np.linspace(0, len(fr) - 1, 5).astype(int)
            im = Image.fromarray(np.hstack([np.array(Image.fromarray(fr[i]).resize((W, H))) for i in idx]))
            ImageDraw.Draw(im).text((4, 3), c, fill=(255, 255, 0))
            rangs.append(np.array(im))
        planche = Image.fromarray(np.vstack(rangs))
        tete = Image.new("RGB", (planche.width, 22), (20, 20, 20))
        ImageDraw.Draw(tete).text((6, 5), f"{g}   {duree:.1f} s", fill=(255, 255, 255))
        out = Image.new("RGB", (planche.width, planche.height + 22)); out.paste(tete, (0, 0)); out.paste(planche, (0, 22))
        dst = sortie / "planches" / cat / f"{stem}.jpg"; dst.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst, quality=80)
        lien = lambda chemin, texte: f"[{texte}]({chemin.replace(' ', '%20')})"
        lignes.append((cat, f, f"{duree:.1f}", rapport.get(g, "?"), "; ".join(notes) or "OK",
                       lien(f"planches/{cat}/{stem}.jpg", "planche"),
                       lien(f"videos/{cat}/{stem}.mov", "vidéo") if (sortie / "videos" / cat / f"{stem}.mov").is_file() else "",
                       lien(f"poses_ik/{cat}/{stem}.png", "poses") if (sortie / "poses_ik" / cat / f"{stem}.png").is_file() else ""))
        print(g, "; ".join(notes) or "OK", flush=True)
    with open(sortie / "README.md", "w", encoding="utf-8") as fo:
        fo.write("# Aperçus 3D des gestes\n\n")
        fo.write("Ce que montre l'app quand on ouvre l'aperçu d'un geste : une vidéo MuJoCo du G1 29 DoF "
                 "avec les mains Inspire RH56DFTP, générée par `render_gesture_video.py` et mise en cache "
                 "sur le robot (`preview_cache/`). Seuls les bras bougent, comme sur le vrai robot.\n\n")
        fo.write("Chaque planche montre les 4 caméras de l'app (face, trois quarts, profil droit, dessus) "
                 "à 5 instants du geste. Générée par `outils_gestes/documenter_apercus.py`.\n\n")
        fo.write("**Vidéo** : un `.mov` léger par geste, les 4 vues en mosaïque (face, trois quarts / "
                 "profil, dessus), produit par `outils_gestes/exporter_apercus.py`. **Poses** : 5 instants "
                 "du geste ; en haut le squelette vu de face (la source mocap quand elle existe, sinon le G1 "
                 "calculé par cinématique directe), en bas le G1 dans l'aperçu MuJoCo au même instant.\n\n")
        fo.write("Colonnes : **Vérification** reprend le statut de `outils_gestes/verification/RAPPORT.md` "
                 "(collisions, vitesse, butées) ; **Contrôle aperçu** dit si les 4 vidéos existent, "
                 "ont la bonne durée, montrent le robot, et si les bras bougent.\n\n")
        ok = sum(1 for l in lignes if l[4] == "OK")
        fo.write(f"{len(lignes)} gestes, {ok} aperçus sans remarque.\n\n")
        fo.write("| Catégorie | Geste | Durée (s) | Vérification | Contrôle aperçu | Planche | Vidéo | Poses |\n"
                 "|---|---|---|---|---|---|---|---|\n")
        for l in lignes:
            fo.write("| " + " | ".join(x.replace("|", "/") for x in l) + " |\n")


if __name__ == "__main__":
    main()
