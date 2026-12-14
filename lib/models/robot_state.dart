import 'hand_state.dart';

class RobotState {
  final bool connected;
  final int latencyMs;
  final double? batteryPercent; // null = source indisponible (testé : ni LowState_ ni rt/sportmodestate ne l'exposent sur ce G1)
  final String mode; // état renvoyé par le robot, ex: "debout", "arrêt"
  final Map<String, double> jointTempsC; // clé = nom exact G1JointIndex (unitree_sdk2)
  final bool armsEnabled;
  final HandTelemetry? leftHand; // main gauche RH56E2 (Modbus, via Jetson)
  final HandTelemetry? rightHand; // main droite RH56E2

  const RobotState({
    required this.connected,
    required this.latencyMs,
    required this.batteryPercent,
    required this.mode,
    required this.jointTempsC,
    required this.armsEnabled,
    this.leftHand,
    this.rightHand,
  });

  factory RobotState.disconnected() => const RobotState(
        connected: false,
        latencyMs: 0,
        batteryPercent: null,
        mode: '—',
        jointTempsC: {},
        armsEnabled: false,
      );

  factory RobotState.fromJson(Map<String, dynamic> json) => RobotState(
        connected: true,
        latencyMs: (json['latency_ms'] as num?)?.toInt() ?? 0,
        batteryPercent: (json['battery_percent'] as num?)?.toDouble(),
        mode: json['mode'] as String? ?? 'inconnu',
        jointTempsC: (json['joint_temps_c'] as Map?)?.map(
              (k, v) => MapEntry(k as String, (v as num).toDouble()),
            ) ??
            {},
        armsEnabled: json['arms_enabled'] as bool? ?? false,
        leftHand: json['left_hand'] != null
            ? HandTelemetry.fromJson(json['left_hand'] as Map<String, dynamic>)
            : null,
        rightHand: json['right_hand'] != null
            ? HandTelemetry.fromJson(json['right_hand'] as Map<String, dynamic>)
            : null,
      );
}
