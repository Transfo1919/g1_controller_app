enum GestureSource { phmr, gmr, manuel }

/// Catégories = sous-dossiers réels de g1_motions_validated sur le robot
/// (ex: ACCAD_retargeted, kungfu_retargeted, video2robt, mains). L'app
/// affiche toutes les catégories renvoyées par le backend — pas de filtre
/// figé côté app, c'est la vraie arborescence du robot.

class Gesture {
  final String id;
  final String name;
  final String category; // = nom du sous-dossier sur le robot
  final String pklFilename; // relatif au sous-dossier, ex: "victory_pose.pkl"
  final Duration duration;
  final GestureSource source;
  final List<String> tags;

  const Gesture({
    required this.id,
    required this.name,
    required this.category,
    required this.pklFilename,
    required this.duration,
    required this.source,
    this.tags = const [],
  });

  /// Chemin complet attendu côté robot : gestures/<category>/<pklFilename>
  String get robotPath => '$category/$pklFilename';

  factory Gesture.fromJson(Map<String, dynamic> json) => Gesture(
        id: json['id'] as String,
        name: json['name'] as String,
        category: json['category'] as String? ?? 'inconnu',
        pklFilename: json['pkl_filename'] as String,
        duration: Duration(milliseconds: (json['duration_ms'] as num).toInt()),
        source: GestureSource.values.firstWhere(
          (s) => s.name == json['source'],
          orElse: () => GestureSource.manuel,
        ),
        tags: (json['tags'] as List?)?.cast<String>() ?? const [],
      );
}
