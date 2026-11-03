/// Modélise la télémétrie des mains Inspire RH56E2 (protocole RH56DFTP,
/// Modbus RTU/TCP + CAN, pilotées depuis la Jetson embarquée — distinct du
/// bus DDS des 29 DoF du corps).
///
/// Champs alignés sur les registres documentés dans le manuel officiel
/// Inspire Robots (RH56DFTP User Manual) :
///   - ANGLE_ACT(m)      → angle réel par DOF
///   - FORCE_ACT(m)      → force réelle appliquée par doigt
///   - CURRENT_ACT(m)    → courant de l'actionneur par DOF
///   - ERROR(m)          → code d'erreur par actionneur
///   - TEMP(m)           → température par actionneur
///   - format "Tactile Sensor Data" → capteurs tactiles (bout du doigt,
///     pulpe, paume), jusqu'à 17 points sur la RH56E2/RH56DFTP.
library;

/// Les 6 DOF motorisés d'une main (ordre Inspire standard).
enum HandDof { pouceRotation, pouceFlexion, indexFinger, majeur, annulaire, auriculaire }

extension HandDofLabel on HandDof {
  String get label {
    switch (this) {
      case HandDof.pouceRotation:
        return 'Pouce (rotation)';
      case HandDof.pouceFlexion:
        return 'Pouce (flexion)';
      case HandDof.indexFinger:
        return 'Index';
      case HandDof.majeur:
        return 'Majeur';
      case HandDof.annulaire:
        return 'Annulaire';
      case HandDof.auriculaire:
        return 'Auriculaire';
    }
  }
}

/// Zones tactiles standard RH56E2 : bout du doigt + pulpe par doigt, plus
/// la paume. (La répartition exacte des 17 points dépend du firmware ; ceci
/// regroupe par zone anatomique pour rester lisible dans l'UI.)
enum TactileZone { bout, pulpe, paume }

/// État d'un actionneur (1 par DOF, registres ANGLE_ACT/FORCE_ACT/
/// CURRENT_ACT/ERROR/TEMP).
class HandActuator {
  final HandDof dof;
  final double angleDeg; // ANGLE_ACT(m) — échelle brute 0-1000 (1000=ouvert, 0=fermé), PAS des degrés (voir hand_control.py)
  final double forceN; // FORCE_ACT(m)
  final double currentMa; // CURRENT_ACT(m)
  final double tempC; // TEMP(m)
  final int errorCode; // ERROR(m) — 0 = pas d'erreur

  const HandActuator({
    required this.dof,
    required this.angleDeg,
    required this.forceN,
    required this.currentMa,
    required this.tempC,
    this.errorCode = 0,
  });

  bool get hasError => errorCode != 0;

  factory HandActuator.fromJson(Map<String, dynamic> json) => HandActuator(
        dof: HandDof.values.firstWhere((d) => d.name == json['dof']),
        angleDeg: (json['angle_deg'] as num).toDouble(),
        forceN: (json['force_n'] as num).toDouble(),
        currentMa: (json['current_ma'] as num).toDouble(),
        tempC: (json['temp_c'] as num).toDouble(),
        errorCode: json['error_code'] as int? ?? 0,
      );
}

/// Lecture tactile agrégée par zone (moyenne/considération intensité de
/// pression, échelle 0-100 pour rester glanceable dans l'UI mobile plutôt
/// que d'afficher les 17 points bruts).
class TactileReading {
  final TactileZone zone;
  final String fingerLabel; // ex: "Index", "Paume"
  final double intensityPercent; // 0-100

  const TactileReading({
    required this.zone,
    required this.fingerLabel,
    required this.intensityPercent,
  });

  factory TactileReading.fromJson(Map<String, dynamic> json) => TactileReading(
        zone: TactileZone.values.firstWhere((z) => z.name == json['zone']),
        fingerLabel: json['finger_label'] as String,
        intensityPercent: (json['intensity_percent'] as num).toDouble(),
      );
}

class HandTelemetry {
  final List<HandActuator> actuators; // 6 entrées, une par HandDof
  final List<TactileReading> tactile; // zones tactiles agrégées

  const HandTelemetry({required this.actuators, required this.tactile});

  bool get hasAnyError => actuators.any((a) => a.hasError);
  double get maxTempC =>
      actuators.isEmpty ? 0 : actuators.map((a) => a.tempC).reduce((a, b) => a > b ? a : b);
  double get maxTactilePercent =>
      tactile.isEmpty ? 0 : tactile.map((t) => t.intensityPercent).reduce((a, b) => a > b ? a : b);

  factory HandTelemetry.fromJson(Map<String, dynamic> json) => HandTelemetry(
        actuators: (json['actuators'] as List)
            .map((e) => HandActuator.fromJson(e as Map<String, dynamic>))
            .toList(),
        tactile: (json['tactile'] as List)
            .map((e) => TactileReading.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
