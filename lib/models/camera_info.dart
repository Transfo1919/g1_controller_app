/// Une caméra du robot, telle que le service caméras de la Thor la voit
/// (server.py /camera/status, relayé depuis la Thor).
class CameraInfo {
  final String name; // nom fixe : ugreen, realsense, nez, main_gauche, main_droite
  final String label;
  final bool plugged;

  const CameraInfo({required this.name, required this.label, required this.plugged});

  factory CameraInfo.fromJson(Map<String, dynamic> json) => CameraInfo(
        name: json['nom'] as String,
        label: (json['libelle'] as String?) ?? json['nom'] as String,
        plugged: (json['branchee'] as bool?) ?? false,
      );
}
