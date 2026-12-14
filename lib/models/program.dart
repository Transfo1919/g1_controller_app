import 'dart:convert';

/// Type d'une étape de programme. Correspond 1:1 aux commandes déjà
/// exposées par G1ApiService — un programme n'est qu'une séquence de ces
/// commandes, rien de nouveau côté robot.
enum ProgramStepType { gesture, armGesture, handGesture, wait }

class ProgramStep {
  final ProgramStepType type;

  /// Selon [type] :
  ///  - gesture      : gesture.id (ex: "video2robt/victory_pose.pkl")
  ///  - armGesture   : ArmGesture.name (ex: "saluer")
  ///  - handGesture  : nom du geste de main
  ///  - wait         : inutilisé
  final String? refId;

  /// Étiquette lisible affichée dans l'éditeur/la liste (nom du geste,
  /// libellé de l'action...). Purement cosmétique, pas renvoyé au robot.
  final String label;

  /// wait         : durée d'attente
  /// (les autres types ignorent ce champ)
  final Duration? waitDuration;

  const ProgramStep({
    required this.type,
    required this.label,
    this.refId,
    this.waitDuration,
  });

  ProgramStep.wait(Duration duration)
      : type = ProgramStepType.wait,
        refId = null,
        label = 'Attendre ${duration.inSeconds}s',
        waitDuration = duration;

  Map<String, dynamic> toJson() => {
        'type': type.name,
        'refId': refId,
        'label': label,
        'waitMs': waitDuration?.inMilliseconds,
      };

  factory ProgramStep.fromJson(Map<String, dynamic> json) => ProgramStep(
        type: ProgramStepType.values.firstWhere((t) => t.name == json['type']),
        refId: json['refId'] as String?,
        label: json['label'] as String? ?? '',
        waitDuration: json['waitMs'] != null ? Duration(milliseconds: json['waitMs'] as int) : null,
      );
}

class Program {
  final String id;
  final String name;
  final List<ProgramStep> steps;

  const Program({required this.id, required this.name, required this.steps});

  Program copyWith({String? name, List<ProgramStep>? steps}) =>
      Program(id: id, name: name ?? this.name, steps: steps ?? this.steps);

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'steps': steps.map((s) => s.toJson()).toList(),
      };

  factory Program.fromJson(Map<String, dynamic> json) => Program(
        id: json['id'] as String,
        name: json['name'] as String,
        // Les anciennes étapes "sdkAction" (marche, posture) ne sont plus pilotées par l'app : on les ignore.
        steps: (json['steps'] as List)
            .cast<Map<String, dynamic>>()
            .where((s) => ProgramStepType.values.any((t) => t.name == s['type']))
            .map(ProgramStep.fromJson)
            .toList(),
      );

  static String encodeList(List<Program> programs) =>
      jsonEncode(programs.map((p) => p.toJson()).toList());

  static List<Program> decodeList(String raw) {
    final List<dynamic> data = jsonDecode(raw) as List<dynamic>;
    return data.map((e) => Program.fromJson(e as Map<String, dynamic>)).toList();
  }
}
