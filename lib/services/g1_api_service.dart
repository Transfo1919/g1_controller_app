import 'dart:async';
import 'dart:convert';
import 'dart:math';
import 'package:http/http.dart' as http;
import 'package:web_socket_channel/web_socket_channel.dart';
import '../models/g1_joints.dart';
import '../models/hand_state.dart';
import '../models/robot_state.dart';
import '../models/gesture.dart';
import '../models/preview_status.dart';
import '../models/arm_gesture.dart';
import '../models/agent_status.dart';
import '../models/camera_info.dart';

/// Client vers l'API custom (Couche 2 : FastAPI/WebSocket) qui tourne sur
/// le PC de développement embarqué du G1. Ne contient AUCUNE logique
/// robotique — juste des appels réseau.
///
/// L'app ne pilote que les bras et les mains : la marche et les jambes
/// restent au contrôleur d'équilibre embarqué du G1.
///
/// Les noms d'endpoints ci-dessous (state, gesture/play, emergency_stop)
/// sont des conventions proposées : à faire correspondre avec l'API réelle
/// une fois la Couche 2 écrite.
abstract class G1ApiService {
  Stream<RobotState> get stateStream;
  /// Tous les messages WS autres que "state" (play_gesture_result,
  /// arm_gesture_result, hand_gesture_result...),
  /// parsés en Map. Utilisé par ProgramRunner pour savoir quand une étape
  /// est vraiment terminée plutôt que de deviner une durée fixe.
  Stream<Map<String, dynamic>> get eventStream;
  Future<List<Gesture>> fetchGestures();
  Future<void> playGesture(String gestureId);
  Future<void> playHandGesture(String name, {String? side}); // side: null=deux mains, "left"/"right"=une main
  Future<List<String>> fetchHandGestureNames(); // liste réelle depuis gestes_mains.pkl
  /// Pinces (servos sur Arduino, via la Thor). Clés "gauche" et "droite",
  /// valeurs "ouverte" ou "fermee" (null si inconnu).
  Future<Map<String, String?>> fetchGripperStates();
  /// Ouvre ou ferme une pince (side : "gauche" ou "droite"). Rend l'état réel des deux.
  Future<Map<String, String?>> setGripper(String side, {required bool close});
  /// Agent vocal G1 i-interim (main.py) : état, lancement dans un mode, arrêt.
  Future<AgentStatus> fetchAgentStatus();
  Future<AgentStatus> startAgent(String mode);
  Future<AgentStatus> stopAgent();
  Future<PreviewStatus> fetchPreviewStatus(String category, String pklFilename, {String camera = 'trois_quarts'});
  Future<void> requestPreviewGeneration(String category, String pklFilename, {String camera = 'trois_quarts'});
  /// URL absolue de la vidéo une fois prête (null si pas de backend, ex: mode démo).
  String? previewVideoUrl(String category, String pklFilename, {String camera = 'trois_quarts'});
  Future<List<ArmGesture>> fetchArmGestures();
  Future<void> playArmGesture(String name);
  Future<void> releaseArmGesture(); // débloque "mains_levees"
  /// Caméras du robot (toutes sur la Thor), avec leur état branchée ou non.
  Future<List<CameraInfo>> fetchCameras();
  /// URL du flux MJPEG d'une caméra, par son nom fixe (ugreen, realsense,
  /// nez, main_gauche, main_droite). Null en mode démo.
  String? visionStreamUrl(String camera);
  Future<void> emergencyStop();
  Future<void> setArmsEnabled(bool enabled);
  Future<void> connect();
  void dispose();

  factory G1ApiService.demo() = _DemoG1ApiService;
  factory G1ApiService.live(String host, {int port}) = _LiveG1ApiService;
}

/// Implémentation "live" : WebSocket pour l'état temps réel + le flux de
/// commandes. À adapter dès que le contrat de la Couche 2 est figé.
class _LiveG1ApiService implements G1ApiService {
  final String host;
  final int port;
  WebSocketChannel? _channel;
  final _stateController = StreamController<RobotState>.broadcast();
  final _eventController = StreamController<Map<String, dynamic>>.broadcast();

  _LiveG1ApiService(this.host, {this.port = 8090});

  @override
  Stream<RobotState> get stateStream => _stateController.stream;

  @override
  Stream<Map<String, dynamic>> get eventStream => _eventController.stream;

  bool _disposed = false;
  Timer? _reconnectTimer;

  @override
  Future<void> connect() => _open();

  /// Ouvre le WebSocket. Si la liaison tombe (téléphone en veille, Wi-Fi qui
  /// décroche, serveur relancé), l'app repasse en "déconnecté" puis retente
  /// toute seule toutes les 2 s, au lieu de rester grisée jusqu'au
  /// redémarrage de l'app.
  Future<void> _open() async {
    final channel = WebSocketChannel.connect(Uri.parse('ws://$host:$port/ws'));
    _channel = channel;
    channel.stream.listen(
      (raw) {
        try {
          final json = jsonDecode(raw as String) as Map<String, dynamic>;
          if (json['type'] == 'state') {
            _stateController.add(RobotState.fromJson(json['data']));
          } else {
            _eventController.add(json);
          }
        } catch (_) {
          // paquet non-JSON ou inattendu : ignoré silencieusement pour
          // ne pas casser le flux d'état.
        }
      },
      onDone: () => _lost(channel),
      onError: (_) => _lost(channel),
      cancelOnError: true,
    );
    await channel.ready;
  }

  void _lost(WebSocketChannel channel) {
    if (_disposed || !identical(channel, _channel)) return;
    _stateController.add(RobotState.disconnected());
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(const Duration(seconds: 2), () async {
      if (_disposed) return;
      try {
        await _open().timeout(const Duration(seconds: 6));
      } catch (_) {
        _lost(_channel!);
      }
    });
  }

  void _send(Map<String, dynamic> payload) {
    _channel?.sink.add(jsonEncode(payload));
  }

  @override
  Future<List<Gesture>> fetchGestures() async {
    // Sans paramètre category : le backend liste tous les sous-dossiers de
    // g1_motions_validated (ACCAD_retargeted, kungfu_retargeted,
    // video2robt, mains...) — reflet direct de la vraie arborescence du
    // robot, pas une catégorie figée côté app.
    final uri = Uri.parse('http://$host:$port/gestures');
    final res = await http.get(uri).timeout(const Duration(seconds: 8));
    if (res.statusCode != 200) {
      throw Exception('Le serveur du robot a répondu ${res.statusCode} pour /gestures');
    }
    final List<dynamic> data = jsonDecode(res.body) as List<dynamic>;
    return data.map((e) => Gesture.fromJson(e as Map<String, dynamic>)).toList();
  }

  @override
  Future<PreviewStatus> fetchPreviewStatus(String category, String pklFilename, {String camera = 'trois_quarts'}) async {
    final uri = Uri.parse(
        'http://$host:$port/gestures/preview_status?category=$category&filename=$pklFilename&camera=$camera');
    final res = await http.get(uri).timeout(const Duration(seconds: 6));
    if (res.statusCode != 200) return PreviewStatus.notStarted;
    return PreviewStatus.fromJson(jsonDecode(res.body) as Map<String, dynamic>);
  }

  @override
  Future<void> requestPreviewGeneration(String category, String pklFilename, {String camera = 'trois_quarts'}) async {
    final uri = Uri.parse(
        'http://$host:$port/gestures/generate_preview?category=$category&filename=$pklFilename&camera=$camera');
    await http.post(uri).timeout(const Duration(seconds: 6));
  }

  @override
  String? previewVideoUrl(String category, String pklFilename, {String camera = 'trois_quarts'}) {
    return 'http://$host:$port/gestures/preview_video?category=$category&filename=$pklFilename&camera=$camera';
  }

  @override
  Future<List<ArmGesture>> fetchArmGestures() async {
    final uri = Uri.parse('http://$host:$port/arm_gestures');
    final res = await http.get(uri).timeout(const Duration(seconds: 8));
    if (res.statusCode != 200) {
      throw Exception('Le serveur du robot a répondu ${res.statusCode} pour /arm_gestures');
    }
    final List<dynamic> data = jsonDecode(res.body) as List<dynamic>;
    return data.map((e) => ArmGesture.fromJson(e as Map<String, dynamic>)).toList();
  }

  @override
  Future<void> playArmGesture(String name) async {
    _send({'type': 'arm_gesture', 'name': name});
  }

  @override
  Future<void> releaseArmGesture() async {
    _send({'type': 'release_arm_gesture'});
  }

  @override
  Future<List<CameraInfo>> fetchCameras() async {
    final res = await http.get(Uri.parse('http://$host:$port/camera/status'))
        .timeout(const Duration(seconds: 6));
    if (res.statusCode != 200) {
      throw Exception('Caméras : le serveur a répondu ${res.statusCode}');
    }
    final List<dynamic> data = jsonDecode(res.body) as List<dynamic>;
    return data.map((e) => CameraInfo.fromJson(e as Map<String, dynamic>)).toList();
  }

  @override
  String? visionStreamUrl(String camera) {
    // Relayé par server.py depuis le service caméras de la Thor.
    return 'http://$host:$port/camera/stream?source=$camera';
  }

  @override
  Future<void> playGesture(String gestureId) async {
    _send({
      'type': 'play_gesture',
      'gesture_id': gestureId,
    });
  }

  @override
  Future<void> playHandGesture(String name, {String? side}) async {
    _send({'type': 'hand_gesture', 'name': name, if (side != null) 'side': side});
  }

  @override
  Future<List<String>> fetchHandGestureNames() async {
    final uri = Uri.parse('http://$host:$port/hand_gestures');
    final res = await http.get(uri).timeout(const Duration(seconds: 8));
    if (res.statusCode != 200) {
      throw Exception('Le serveur du robot a répondu ${res.statusCode} pour /hand_gestures');
    }
    final List<dynamic> data = jsonDecode(res.body) as List<dynamic>;
    return data.cast<String>();
  }

  Map<String, String?> _gripperStates(http.Response res) {
    if (res.statusCode != 200) {
      String detail = res.body;
      try {
        detail = (jsonDecode(res.body) as Map<String, dynamic>)['detail']?.toString() ?? res.body;
      } catch (_) {}
      throw Exception('Pinces : $detail');
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    return {for (final e in data.entries) e.key: e.value as String?};
  }

  @override
  Future<Map<String, String?>> fetchGripperStates() async {
    final res = await http.get(Uri.parse('http://$host:$port/pinces')).timeout(const Duration(seconds: 8));
    return _gripperStates(res);
  }

  @override
  Future<Map<String, String?>> setGripper(String side, {required bool close}) async {
    final action = close ? 'fermer' : 'ouvrir';
    final res = await http
        .post(Uri.parse('http://$host:$port/pinces/$side/$action'))
        .timeout(const Duration(seconds: 12));
    return _gripperStates(res);
  }

  AgentStatus _agentStatus(http.Response res) {
    if (res.statusCode != 200) {
      String detail = res.body;
      try {
        detail = (jsonDecode(res.body) as Map<String, dynamic>)['detail']?.toString() ?? res.body;
      } catch (_) {}
      throw Exception('Agent : $detail');
    }
    return AgentStatus.fromJson(jsonDecode(res.body) as Map<String, dynamic>);
  }

  @override
  Future<AgentStatus> fetchAgentStatus() async =>
      _agentStatus(await http.get(Uri.parse('http://$host:$port/agent')).timeout(const Duration(seconds: 6)));

  @override
  Future<AgentStatus> startAgent(String mode) async => _agentStatus(
      await http.post(Uri.parse('http://$host:$port/agent/lancer/$mode')).timeout(const Duration(seconds: 10)));

  @override
  Future<AgentStatus> stopAgent() async => _agentStatus(
      await http.post(Uri.parse('http://$host:$port/agent/arreter')).timeout(const Duration(seconds: 20)));

  @override
  Future<void> emergencyStop() async => _send({'type': 'emergency_stop'});

  @override
  Future<void> setArmsEnabled(bool enabled) async =>
      _send({'type': 'arms_enabled', 'value': enabled});

  @override
  void dispose() {
    _disposed = true;
    _reconnectTimer?.cancel();
    _channel?.sink.close();
    _stateController.close();
    _eventController.close();
  }
}

/// Implémentation "démo" : génère des données plausibles en local, pour
/// travailler l'interface sans backend branché.
class _DemoG1ApiService implements G1ApiService {
  final _stateController = StreamController<RobotState>.broadcast();
  final _eventController = StreamController<Map<String, dynamic>>.broadcast();
  Timer? _ticker;
  final _rand = Random();
  double _battery = 87;

  @override
  Stream<RobotState> get stateStream => _stateController.stream;

  @override
  Stream<Map<String, dynamic>> get eventStream => _eventController.stream;

  @override
  Future<void> connect() async {
    await Future.delayed(const Duration(milliseconds: 600));
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      _battery = max(0, _battery - 0.01);
      _stateController.add(RobotState(
        connected: true,
        latencyMs: 18 + _rand.nextInt(14),
        batteryPercent: _battery,
        mode: 'debout',
        // Les 29 vraies articulations G1 (noms G1JointIndex), pas des
        // valeurs génériques — cohérent avec ce que montre Unitree Explore.
        jointTempsC: {
          for (final j in g1Joints) j.name: 30 + _rand.nextInt(20).toDouble(),
        },
        armsEnabled: false,
        leftHand: _demoHand(),
        rightHand: _demoHand(),
      ));
    });
  }

  HandTelemetry _demoHand() {
    return HandTelemetry(
      actuators: HandDof.values
          .map((d) => HandActuator(
                dof: d,
                angleDeg: _rand.nextInt(90).toDouble(),
                forceN: _rand.nextDouble() * 5,
                currentMa: 100 + _rand.nextInt(300).toDouble(),
                tempC: 28 + _rand.nextInt(15).toDouble(),
              ))
          .toList(),
      tactile: [
        for (final finger in ['Pouce', 'Index', 'Majeur', 'Annulaire', 'Auriculaire'])
          TactileReading(
            zone: TactileZone.bout,
            fingerLabel: finger,
            intensityPercent: _rand.nextDouble() * 40,
          ),
        TactileReading(
          zone: TactileZone.paume,
          fingerLabel: 'Paume',
          intensityPercent: _rand.nextDouble() * 20,
        ),
      ],
    );
  }

  @override
  Future<List<Gesture>> fetchGestures() async {
    await Future.delayed(const Duration(milliseconds: 400));
    // Reflète la vraie arborescence g1_motions_validated/ du robot
    // (voir robot_backend/server.py) — plusieurs catégories = plusieurs
    // sous-dossiers, pas un filtre "bras" figé.
    return const [
      Gesture(
        id: 'video2robt/wave_01.pkl',
        name: 'Salut de la main',
        category: 'video2robt',
        pklFilename: 'wave_01.pkl',
        duration: Duration(seconds: 3),
        source: GestureSource.gmr,
        tags: ['social'],
      ),
      Gesture(
        id: 'video2robt/victory_pose.pkl',
        name: 'Victoire',
        category: 'video2robt',
        pklFilename: 'victory_pose.pkl',
        duration: Duration(seconds: 5),
        source: GestureSource.gmr,
        tags: ['social'],
      ),
      Gesture(
        id: 'kungfu_retargeted/point_dir_01.pkl',
        name: 'Pointer une direction',
        category: 'kungfu_retargeted',
        pklFilename: 'point_dir_01.pkl',
        duration: Duration(seconds: 2),
        source: GestureSource.gmr,
        tags: [],
      ),
    ];
  }

  @override
  Future<void> playGesture(String gestureId) async {
    await Future.delayed(const Duration(milliseconds: 200));
    _eventController.add({'type': 'play_gesture_result', 'gesture_id': gestureId, 'status': 'termine'});
  }

  @override
  Future<void> playHandGesture(String name, {String? side}) async {
    await Future.delayed(const Duration(milliseconds: 200));
    _eventController.add({'type': 'hand_gesture_result', 'status': 'termine'});
  }

  @override
  Future<List<String>> fetchHandGestureNames() async {
    await Future.delayed(const Duration(milliseconds: 200));
    // Reflète les 13 gestes réels de gestes_defaut.py, pour un mode démo cohérent.
    return const [
      'ouverte100', 'ouverte70', 'ouverte30', 'fermé', 'fermé_pouce_lever',
      'pointe', 'en_v', 'insulte', 'telephone', 'spiderman', 'karate', 'pince', 'puit',
    ];
  }

  final Map<String, String?> _grippers = {'gauche': 'ouverte', 'droite': 'ouverte'};

  String? _agentMode;

  @override
  Future<AgentStatus> fetchAgentStatus() async =>
      AgentStatus(active: _agentMode != null, mode: _agentMode, modes: AgentStatus.defaultModes);

  @override
  Future<AgentStatus> startAgent(String mode) async {
    await Future.delayed(const Duration(milliseconds: 500));
    _agentMode = mode;
    return fetchAgentStatus();
  }

  @override
  Future<AgentStatus> stopAgent() async {
    await Future.delayed(const Duration(milliseconds: 800));
    _agentMode = null;
    return fetchAgentStatus();
  }

  @override
  Future<Map<String, String?>> fetchGripperStates() async {
    await Future.delayed(const Duration(milliseconds: 200));
    return Map.of(_grippers);
  }

  @override
  Future<Map<String, String?>> setGripper(String side, {required bool close}) async {
    await Future.delayed(const Duration(milliseconds: 600)); // ~0,6 s comme le vrai servo
    _grippers[side] = close ? 'fermee' : 'ouverte';
    return Map.of(_grippers);
  }

  @override
  Future<PreviewStatus> fetchPreviewStatus(String category, String pklFilename, {String camera = 'trois_quarts'}) async {
    return PreviewStatus.notStarted; // mode démo : pas de rendu MuJoCo disponible
  }

  @override
  Future<void> requestPreviewGeneration(String category, String pklFilename, {String camera = 'trois_quarts'}) async {}

  @override
  String? previewVideoUrl(String category, String pklFilename, {String camera = 'trois_quarts'}) => null;

  @override
  Future<List<ArmGesture>> fetchArmGestures() async {
    await Future.delayed(const Duration(milliseconds: 200));
    return const [
      ArmGesture(name: 'saluer', label: 'Saluer', interactive: false),
      ArmGesture(name: 'serrer_main', label: 'Serrer la main', interactive: false),
      ArmGesture(name: 'tope_la', label: 'Tope là', interactive: false),
      ArmGesture(name: 'calin', label: 'Câlin', interactive: false),
      ArmGesture(name: 'applaudir', label: 'Applaudir', interactive: false),
      ArmGesture(name: 'coeur', label: 'Cœur', interactive: false),
      ArmGesture(name: 'mains_levees', label: 'Mains levées (interactif)', interactive: true),
      ArmGesture(name: 'refus', label: 'Refus', interactive: false),
    ];
  }

  @override
  Future<void> playArmGesture(String name) async {
    await Future.delayed(const Duration(milliseconds: 200));
    _eventController.add({'type': 'arm_gesture_result', 'name': name, 'status': 'termine'});
  }

  @override
  Future<void> releaseArmGesture() async {
    await Future.delayed(const Duration(milliseconds: 200));
  }

  @override
  String? visionStreamUrl(String camera) => null;

  @override
  Future<List<CameraInfo>> fetchCameras() async => const [
        CameraInfo(name: 'ugreen', label: 'Tête (table)', plugged: true),
        CameraInfo(name: 'realsense', label: 'RealSense', plugged: true),
        CameraInfo(name: 'nez', label: 'Nez', plugged: false),
        CameraInfo(name: 'main_gauche', label: 'Main gauche', plugged: false),
        CameraInfo(name: 'main_droite', label: 'Main droite', plugged: false),
      ];

  @override
  Future<void> emergencyStop() async {}

  @override
  Future<void> setArmsEnabled(bool enabled) async {}

  @override
  void dispose() {
    _ticker?.cancel();
    _stateController.close();
    _eventController.close();
  }
}
