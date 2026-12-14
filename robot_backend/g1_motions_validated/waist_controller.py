"""
waist_controller.py — Étend G1_29_ArmController pour piloter aussi la taille via arm_sdk.

POURQUOI UNE SOUS-CLASSE
    G1_29_ArmController (unitree_lerobot) ne pilote que les 14 DoF de bras : la taille
    (indices 12-14) est verrouillée sur sa position de départ à l'initialisation et n'est
    jamais réécrite par la boucle de publication.

    Ce n'est PAS une limite du firmware : l'exemple officiel Unitree
    (unitree_sdk2_python/example/g1/high_level/g1_arm7_sdk_dds_example.py, lignes 97-100)
    inclut explicitement WaistYaw/WaistRoll/WaistPitch dans le même tableau de joints que
    les bras, publiés sur le même topic `rt/arm_sdk` avec le même mélange de poids que le
    contrôleur d'équilibre. La taille est donc pilotable SANS sortir du sport mode — c'est
    juste que ce wrapper particulier ne l'expose pas.

    On sous-classe plutôt que de forker robot_arm.py : Python résout _ctrl_motor_state
    dynamiquement, donc l'override ci-dessous remplace la boucle de publication du parent
    sans dupliquer son code d'initialisation (DDS, verrouillage des jambes, thread de
    souscription).

GAINS
    La taille n'est PAS dans la liste _Is_weak_motor du parent : elle hérite donc de
    kp_high=300/kd_high=3 au verrouillage initial (même réglage que les jambes), plus
    rigide que l'épaule (kp_low=80). C'est cohérent avec la masse du torse. Conservé tel
    quel par défaut ; réglable comme pour l'épaule si le suivi s'avère insuffisant.
"""

import time
import numpy as np

from unitree_lerobot.eval_robot.robot_control.robot_arm import (
    G1_29_ArmController, G1_29_JointIndex, G1_29_JointArmIndex)

IDX_TAILLE = [G1_29_JointIndex.kWaistYaw, G1_29_JointIndex.kWaistRoll,
              G1_29_JointIndex.kWaistPitch]


class G1_29_ArmWaistController(G1_29_ArmController):
    def __init__(self, motion_mode=True, simulation_mode=False):
        # Doivent exister AVANT super().__init__() : le thread de publication démarre à
        # la toute fin de __init__ parent et lit ces attributs dès sa première itération.
        self.waist_q_target = np.zeros(3)
        self.waist_tauff_target = np.zeros(3)
        super().__init__(motion_mode=motion_mode, simulation_mode=simulation_mode)

    def ctrl_waist(self, q_target, tauff_target=None):
        with self.ctrl_lock:
            self.waist_q_target = q_target
            self.waist_tauff_target = np.zeros(3) if tauff_target is None else tauff_target

    def get_current_waist_q(self):
        data = self.lowstate_buffer.GetData()
        return np.array([data.motor_state[id].q for id in IDX_TAILLE])

    def clip_waist_q_target(self, target_q, velocity_limit):
        """Même écrêtage que clip_arm_q_target du parent, appliqué à la taille."""
        current_q = self.get_current_waist_q()
        delta = target_q - current_q
        motion_scale = np.max(np.abs(delta)) / (velocity_limit * self.control_dt)
        return current_q + delta / max(motion_scale, 1.0)

    def _ctrl_motor_state(self):
        """Réplique la boucle du parent (robot_arm.py) en y ajoutant la taille."""
        if self.motion_mode:
            self.msg.motor_cmd[G1_29_JointIndex.kNotUsedJoint0].q = 1.0

        while True:
            start_time = time.time()

            with self.ctrl_lock:
                arm_q_target = self.q_target
                arm_tauff_target = self.tauff_target
                waist_q_target = self.waist_q_target
                waist_tauff_target = self.waist_tauff_target

            if self.simulation_mode:
                clipped_arm_q = arm_q_target
                clipped_waist_q = waist_q_target
            else:
                clipped_arm_q = self.clip_arm_q_target(arm_q_target, velocity_limit=self.arm_velocity_limit)
                clipped_waist_q = self.clip_waist_q_target(waist_q_target, velocity_limit=self.arm_velocity_limit)

            for idx, id in enumerate(G1_29_JointArmIndex):
                self.msg.motor_cmd[id].q = clipped_arm_q[idx]
                self.msg.motor_cmd[id].dq = 0
                self.msg.motor_cmd[id].tau = arm_tauff_target[idx]

            for idx, id in enumerate(IDX_TAILLE):
                self.msg.motor_cmd[id].q = clipped_waist_q[idx]
                self.msg.motor_cmd[id].dq = 0
                self.msg.motor_cmd[id].tau = waist_tauff_target[idx]

            self.msg.crc = self.crc.Crc(self.msg)
            self.lowcmd_publisher.Write(self.msg)

            if self._speed_gradual_max is True:
                t_elapsed = start_time - self._gradual_start_time
                self.arm_velocity_limit = 20.0 + (10.0 * min(1.0, t_elapsed / 5.0))

            elapsed = time.time() - start_time
            sleep_time = max(0, self.control_dt - elapsed)
            time.sleep(sleep_time)
