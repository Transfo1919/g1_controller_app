/// État de l'agent vocal G1 i-interim (main.py) sur le robot.
class AgentStatus {
  final bool active;
  /// Mode en cours ("iinterim", "cdg", "daneel"), null si arrêté ou lancé sans --mode.
  final String? mode;
  /// Modes disponibles : identifiant -> libellé.
  final Map<String, String> modes;

  const AgentStatus({required this.active, this.mode, required this.modes});

  static const defaultModes = {
    'iinterim': 'Agence i-interim',
    'cdg': 'Terminal 2F CDG',
    'daneel': 'Interprète fr / zh',
  };

  factory AgentStatus.fromJson(Map<String, dynamic> j) => AgentStatus(
        active: j['actif'] == true,
        mode: j['mode'] as String?,
        modes: (j['modes'] as Map<String, dynamic>?)?.map((k, v) => MapEntry(k, v.toString())) ?? defaultModes,
      );
}
