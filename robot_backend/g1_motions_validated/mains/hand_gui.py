"""
hand_gui.py — Interface tkinter pour piloter les mains Inspire et enregistrer leurs états.

Lancement (sur le bureau de la Jetson, ou en VNC/X11 forwarding) :
    DISPLAY=:0 python3 hand_gui.py            # les deux mains
    DISPLAY=:0 python3 hand_gui.py --hand r   # main droite seule

Fonctionne sous python3 et python3.8 : toute l'I/O Modbus passe par hand_control.py,
qui détecte la version de pymodbus (cf. _UNIT_KW).

CE QUE FAIT L'INTERFACE
    • 6 curseurs par main (position 0=ouvert … 2000=fermé), envoi en direct
    • lecture live position / angle / force / température, rafraîchie à ~15 Hz
    • mode SOUPLE (teach) : la main cède sous les doigts et tient la pose — c'est
      la seule façon de bouger les doigts à la main, les actionneurs ne sont pas
      rétro-entraînables tant que FORCE_SET est haut
    • capture de poses nommées + rejeu
    • enregistrement continu horodaté -> .pkl par défaut, .json si tu tapes l'extension
      (même structure que hand_control.py ; relecture via hand_control.charger())

ARCHITECTURE (important si tu modifies)
    tkinter n'est pas thread-safe : un thread worker par main fait TOUTE l'I/O Modbus
    et dépose l'état dans un dict sous verrou ; l'interface ne fait que lire ce dict
    depuis le thread principal via root.after(). Les commandes descendent par une
    queue.Queue. Aucun appel Modbus n'est fait depuis un callback tkinter.
"""

import sys
import time
import queue
import argparse
import threading
import traceback
from datetime import datetime

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import hand_control as hc
from hand_worker import (HandWorker, demarrer_workers, POLL_HZ, POS_MIN, POS_MAX,
                         PRESETS, SIDE_LABEL)

# ── Panneau d'une main ──────────────────────────────────────────────────────
class HandPanel(ttk.LabelFrame):
    def __init__(self, master, worker):
        super().__init__(master, text=f"Main {SIDE_LABEL[worker.side]} — {worker.hand.ip}")
        self.worker = worker
        self.poses = {}
        self._suppress = False      # évite la boucle curseur -> commande -> curseur

        self.scales, self.readouts = [], []
        for i, nom in enumerate(hc.FINGER_NAMES):
            ttk.Label(self, text=nom, width=11, anchor="e").grid(
                row=i, column=0, sticky="e", padx=(6, 4), pady=1)
            s = tk.Scale(self, from_=POS_MIN, to=POS_MAX, orient="horizontal",
                         length=240, showvalue=True, resolution=10,
                         command=lambda v, idx=i: self._on_slider(idx))
            s.grid(row=i, column=1, sticky="ew", pady=1)
            self.scales.append(s)

            r = ttk.Label(self, text="—", width=30, font=("TkFixedFont", 9))
            r.grid(row=i, column=2, sticky="w", padx=(8, 6))
            self.readouts.append(r)

        # — commandes —
        barre = ttk.Frame(self)
        barre.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(8, 2), padx=6)

        self.var_teach = tk.BooleanVar(value=False)
        ttk.Checkbutton(barre, text="Mode SOUPLE (bouger à la main)",
                        variable=self.var_teach, command=self._on_teach).pack(side="left")

        ttk.Label(barre, text="  Preset:").pack(side="left")
        self.cb_preset = ttk.Combobox(barre, values=list(PRESETS), width=9, state="readonly")
        self.cb_preset.pack(side="left", padx=3)
        self.cb_preset.bind("<<ComboboxSelected>>", self._on_preset)

        ttk.Button(barre, text="Erreurs ↺", width=10,
                   command=lambda: self.worker.send("clear_errors")).pack(side="left", padx=3)

        # — poses —
        pose_bar = ttk.Frame(self)
        pose_bar.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(2, 6), padx=6)
        ttk.Label(pose_bar, text="Pose:").pack(side="left")
        self.e_pose = ttk.Entry(pose_bar, width=12)
        self.e_pose.pack(side="left", padx=3)
        ttk.Button(pose_bar, text="Capturer", width=9,
                   command=self._capture_pose).pack(side="left", padx=2)
        self.cb_poses = ttk.Combobox(pose_bar, values=[], width=12, state="readonly")
        self.cb_poses.pack(side="left", padx=3)
        ttk.Button(pose_bar, text="Rejouer", width=8,
                   command=self._replay_pose).pack(side="left", padx=2)

        self.lbl_etat = ttk.Label(self, text="connexion…", foreground="#888")
        self.lbl_etat.grid(row=8, column=0, columnspan=3, sticky="w", padx=6, pady=(0, 6))

        self.columnconfigure(1, weight=1)

    # — callbacks UI —
    def _on_slider(self, _idx):
        if self._suppress:
            return
        self.worker.send("positions", [int(s.get()) for s in self.scales])

    def _on_teach(self):
        actif = self.var_teach.get()
        self.worker.send("teach", actif)
        etat = "disabled" if actif else "normal"
        for s in self.scales:
            s.configure(state=etat)

    def _on_preset(self, _evt):
        nom = self.cb_preset.get()
        if nom not in PRESETS:
            return
        if self.var_teach.get():           # sinon la boucle de suivi l'écrase aussitôt
            self.var_teach.set(False)
            self._on_teach()
        self._set_scales(PRESETS[nom])
        self.worker.send("positions", PRESETS[nom])

    def _capture_pose(self):
        state, _ = self.worker.snapshot()
        if not state:
            return
        nom = self.e_pose.get().strip() or f"pose{len(self.poses) + 1}"
        self.poses[nom] = list(state["position"])
        self.cb_poses["values"] = list(self.poses)
        self.cb_poses.set(nom)
        self.e_pose.delete(0, "end")

    def _replay_pose(self):
        nom = self.cb_poses.get()
        if nom not in self.poses:
            return
        if self.var_teach.get():
            self.var_teach.set(False)
            self._on_teach()
        self._set_scales(self.poses[nom])
        self.worker.send("positions", self.poses[nom])

    def _set_scales(self, positions):
        self._suppress = True
        for s, v in zip(self.scales, positions):
            s.set(v)
        self._suppress = False

    # — rafraîchissement, appelé depuis le thread principal —
    def refresh(self):
        state, err = self.worker.snapshot()
        if err:
            self.lbl_etat.configure(text=f"⚠ {err}", foreground="#c00")
            return
        if not state:
            return

        pos, ang, force = state["position"], state["angle"], state["force"]
        for i, lbl in enumerate(self.readouts):
            lbl.configure(text=f"pos {pos[i]:>4}  ang {ang[i]:>4}  {force[i]:>5} g")

        # En mode souple les curseurs suivent la main au lieu de la piloter.
        if self.var_teach.get():
            self._set_scales(pos)

        self.lbl_etat.configure(
            text="souple — bouge les doigts à la main" if self.var_teach.get() else "rigide",
            foreground="#080" if self.var_teach.get() else "#888")


# ── Fenêtre principale ──────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self, workers):
        super().__init__()
        self.title("Mains Inspire — pilotage & enregistrement")
        self.workers = workers

        mains = ttk.Frame(self)
        mains.pack(fill="both", expand=True, padx=8, pady=8)
        self.panels = []
        for col, w in enumerate(workers):
            p = HandPanel(mains, w)
            p.grid(row=0, column=col, sticky="nsew", padx=4)
            mains.columnconfigure(col, weight=1)
            self.panels.append(p)

        # — enregistrement —
        rec = ttk.LabelFrame(self, text="Enregistrement")
        rec.pack(fill="x", padx=12, pady=(0, 10))
        self.btn_rec = ttk.Button(rec, text="⏺ Démarrer", width=13, command=self._toggle_rec)
        self.btn_rec.pack(side="left", padx=6, pady=6)
        self.lbl_rec = ttk.Label(rec, text="à l'arrêt")
        self.lbl_rec.pack(side="left", padx=6)
        ttk.Button(rec, text="💾 Enregistrer sous…", command=self._save).pack(side="right", padx=6)
        ttk.Button(rec, text="Poses → JSON", command=self._save_poses).pack(side="right", padx=6)

        self.dernier_log = None
        self.protocol("WM_DELETE_WINDOW", self._quit)
        self.after(UI_REFRESH_MS, self._tick)

    def _tick(self):
        for p in self.panels:
            p.refresh()
        if any(w.is_recording() for w in self.workers):
            n = max(w.n_frames() for w in self.workers)
            self.lbl_rec.configure(text=f"⏺ en cours — {n} frames", foreground="#c00")
        self.after(UI_REFRESH_MS, self._tick)

    def _toggle_rec(self):
        if any(w.is_recording() for w in self.workers):
            self.dernier_log = {w.side: w.stop_recording() for w in self.workers}
            n = max((len(v) for v in self.dernier_log.values()), default=0)
            self.btn_rec.configure(text="⏺ Démarrer")
            self.lbl_rec.configure(text=f"arrêté — {n} frames en mémoire", foreground="#080")
        else:
            for w in self.workers:
                w.start_recording()
            self.btn_rec.configure(text="⏹ Arrêter")
            self.lbl_rec.configure(text="⏺ en cours…", foreground="#c00")

    def _save(self):
        if any(w.is_recording() for w in self.workers):
            messagebox.showwarning("Enregistrement", "Arrête l'enregistrement d'abord.")
            return
        if not self.dernier_log:
            messagebox.showinfo("Enregistrement", "Rien à sauvegarder.")
            return
        chemin = filedialog.asksaveasfilename(
            defaultextension=".pkl", initialfile="log_mains.pkl",
            filetypes=[("Pickle", "*.pkl"), ("JSON", "*.json")])
        if not chemin:
            return
        hc.sauvegarder(chemin, {
            "date": datetime.now().isoformat(timespec="seconds"),
            "poll_hz": POLL_HZ,
            "finger_order": hc.FINGER_NAMES,
            "position_range": "0-2000, 0=ouvert 2000=fermé",
            "angle_range": "0-1000, 1000=ouvert 0=fermé",
            "force_range": "-4000 à 4000 grammes",
            "hand_ip_mapping": dict(hc.HAND_IPS),
            "hand_ip_mapping_verified": True,  # vérifié physiquement 2026-08-05
            "frames": self.dernier_log,
        })
        messagebox.showinfo("Enregistrement", f"Écrit dans {chemin}")

    def _save_poses(self):
        poses = {p.worker.side: p.poses for p in self.panels if p.poses}
        if not poses:
            messagebox.showinfo("Poses", "Aucune pose capturée.")
            return
        chemin = filedialog.asksaveasfilename(
            defaultextension=".pkl", initialfile="poses_mains.pkl",
            filetypes=[("Pickle", "*.pkl"), ("JSON", "*.json")])
        if not chemin:
            return
        hc.sauvegarder(chemin, {"finger_order": hc.FINGER_NAMES, "poses": poses})
        messagebox.showinfo("Poses", f"Écrit dans {chemin}")

    def _quit(self):
        # On repasse les mains en rigide avant de fermer, sinon elles restent molles.
        for w in self.workers:
            if w.teach:
                w.send("teach", False)
        time.sleep(0.3)
        for w in self.workers:
            w.shutdown()
        for w in self.workers:
            w.join(timeout=1.5)
        self.destroy()


def main():
    ap = argparse.ArgumentParser(description="Interface tkinter mains Inspire")
    ap.add_argument("--hand", choices=["r", "l", "both"], default="both")
    args = ap.parse_args()

    sides = {"r": ["right"], "l": ["left"], "both": ["right", "left"]}[args.hand]

    # Laisse le temps aux workers de tenter la connexion avant d'ouvrir la fenêtre,
    # pour pouvoir échouer proprement en console plutôt que sur une UI morte.
    vivants, morts = demarrer_workers(sides)
    for side, err in morts:
        print(f"[{side}] {err}", file=sys.stderr)
    if not vivants:
        print("Aucune main joignable — vérifie le réseau 192.168.123.x", file=sys.stderr)
        return 1

    App(vivants).mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except tk.TclError as e:
        print(f"tkinter n'a pas pu ouvrir de fenêtre ({e}).\n"
              f"DISPLAY vaut '{__import__('os').environ.get('DISPLAY', '')}' — "
              f"relance avec DISPLAY=:0 python3 hand_gui.py", file=sys.stderr)
        sys.exit(1)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
