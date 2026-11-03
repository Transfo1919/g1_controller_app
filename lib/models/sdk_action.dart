/// Action prédéfinie du SDK Unitree (LocoClient : damp, stand up, wave
/// hand, shake hand...). Liste fixe côté backend, pas scannée sur disque
/// comme les gestes .pkl.
class SdkAction {
  final String name;
  final String label;
  final bool reliable; // false = déclenchement SDK non garanti sur tous les firmwares (voir sdk_actions.py)

  const SdkAction({required this.name, required this.label, required this.reliable});

  factory SdkAction.fromJson(Map<String, dynamic> json) => SdkAction(
        name: json['name'] as String,
        label: json['label'] as String,
        reliable: json['reliable'] as bool? ?? true,
      );
}
