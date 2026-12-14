/// Geste haut niveau via G1ArmActionClient.ExecuteAction (salutations,
/// câlin, cœur, etc.) — distinct des .pkl rejoués par play_motion.py et
/// des actions de locomotion du SDK, que l'app ne pilote plus.
class ArmGesture {
  final String name;
  final String label;
  final bool interactive; // "mains_levees" : maintient la pose jusqu'à relâchement explicite

  const ArmGesture({required this.name, required this.label, required this.interactive});

  factory ArmGesture.fromJson(Map<String, dynamic> json) => ArmGesture(
        name: json['name'] as String,
        label: json['label'] as String,
        interactive: json['interactive'] as bool? ?? false,
      );
}
