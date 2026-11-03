/// État de la génération d'une preview vidéo MuJoCo pour un geste donné —
/// mise en cache côté robot (voir server.py `preview_cache/`), donc générée
/// une seule fois puis instantanée ensuite.
class PreviewStatus {
  final bool ready;
  final bool generating;

  const PreviewStatus({required this.ready, required this.generating});

  factory PreviewStatus.fromJson(Map<String, dynamic> json) => PreviewStatus(
        ready: json['ready'] as bool? ?? false,
        generating: json['generating'] as bool? ?? false,
      );

  static const notStarted = PreviewStatus(ready: false, generating: false);
}
