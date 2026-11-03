/// Référence des 29 articulations du G1 EDU (29 DoF), noms exacts tirés de
/// l'énumération G1JointIndex (unitree_sdk2). Source : table officielle
/// Unitree, relayée par docs.westonrobot.com/tutorial/unitree/g1_dev_guide.
///
/// Sert à regrouper la télémétrie par zone (jambes/taille/bras) dans le
/// Dashboard, comme dans l'app Unitree Explore.
enum JointZone { jambeGauche, jambeDroite, taille, brasGauche, brasDroit }

class JointRef {
  final int index;
  final String name; // nom technique (ex: L_LEG_HIP_PITCH)
  final String label; // libellé FR affiché dans l'app
  final JointZone zone;

  const JointRef(this.index, this.name, this.label, this.zone);
}

/// Les 29 articulations dans l'ordre officiel G1JointIndex (0-28).
const List<JointRef> g1Joints = [
  JointRef(0, 'L_LEG_HIP_PITCH', 'Hanche G (pitch)', JointZone.jambeGauche),
  JointRef(1, 'L_LEG_HIP_ROLL', 'Hanche G (roll)', JointZone.jambeGauche),
  JointRef(2, 'L_LEG_HIP_YAW', 'Hanche G (yaw)', JointZone.jambeGauche),
  JointRef(3, 'L_LEG_KNEE', 'Genou G', JointZone.jambeGauche),
  JointRef(4, 'L_LEG_ANKLE_PITCH', 'Cheville G (pitch)', JointZone.jambeGauche),
  JointRef(5, 'L_LEG_ANKLE_ROLL', 'Cheville G (roll)', JointZone.jambeGauche),

  JointRef(6, 'R_LEG_HIP_PITCH', 'Hanche D (pitch)', JointZone.jambeDroite),
  JointRef(7, 'R_LEG_HIP_ROLL', 'Hanche D (roll)', JointZone.jambeDroite),
  JointRef(8, 'R_LEG_HIP_YAW', 'Hanche D (yaw)', JointZone.jambeDroite),
  JointRef(9, 'R_LEG_KNEE', 'Genou D', JointZone.jambeDroite),
  JointRef(10, 'R_LEG_ANKLE_PITCH', 'Cheville D (pitch)', JointZone.jambeDroite),
  JointRef(11, 'R_LEG_ANKLE_ROLL', 'Cheville D (roll)', JointZone.jambeDroite),

  JointRef(12, 'WAIST_YAW', 'Taille (yaw)', JointZone.taille),
  JointRef(13, 'WAIST_ROLL', 'Taille (roll)', JointZone.taille),
  JointRef(14, 'WAIST_PITCH', 'Taille (pitch)', JointZone.taille),

  JointRef(15, 'L_SHOULDER_PITCH', 'Épaule G (pitch)', JointZone.brasGauche),
  JointRef(16, 'L_SHOULDER_ROLL', 'Épaule G (roll)', JointZone.brasGauche),
  JointRef(17, 'L_SHOULDER_YAW', 'Épaule G (yaw)', JointZone.brasGauche),
  JointRef(18, 'L_ELBOW', 'Coude G', JointZone.brasGauche),
  JointRef(19, 'L_WRIST_ROLL', 'Poignet G (roll)', JointZone.brasGauche),
  JointRef(20, 'L_WRIST_PITCH', 'Poignet G (pitch)', JointZone.brasGauche),
  JointRef(21, 'L_WRIST_YAW', 'Poignet G (yaw)', JointZone.brasGauche),

  JointRef(22, 'R_SHOULDER_PITCH', 'Épaule D (pitch)', JointZone.brasDroit),
  JointRef(23, 'R_SHOULDER_ROLL', 'Épaule D (roll)', JointZone.brasDroit),
  JointRef(24, 'R_SHOULDER_YAW', 'Épaule D (yaw)', JointZone.brasDroit),
  JointRef(25, 'R_ELBOW', 'Coude D', JointZone.brasDroit),
  JointRef(26, 'R_WRIST_ROLL', 'Poignet D (roll)', JointZone.brasDroit),
  JointRef(27, 'R_WRIST_PITCH', 'Poignet D (pitch)', JointZone.brasDroit),
  JointRef(28, 'R_WRIST_YAW', 'Poignet D (yaw)', JointZone.brasDroit),
];

extension JointZoneLabel on JointZone {
  String get label {
    switch (this) {
      case JointZone.jambeGauche:
        return 'Jambe gauche';
      case JointZone.jambeDroite:
        return 'Jambe droite';
      case JointZone.taille:
        return 'Taille';
      case JointZone.brasGauche:
        return 'Bras gauche';
      case JointZone.brasDroit:
        return 'Bras droit';
    }
  }
}
