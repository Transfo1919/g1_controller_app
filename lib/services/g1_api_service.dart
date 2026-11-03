import 'dart:async';
import 'dart:convert';
import 'dart:math';
import 'package:http/http.dart' as http;
import 'package:web_socket_channel/web_socket_channel.dart';
import '../models/g1_joints.dart';
import '../models/hand_state.dart';
import '../models/robot_state.dart';
import '../models/gesture.dart';
import '../models/sdk_action.dart';
import '../models/preview_status.dart';
import '../models/arm_gesture.dart';

/// Client vers l'API custom (Couche 2 : FastAPI/WebSocket) qui tourne sur
/// le PC de développement embarqué du G1. Ne contient AUCUNE logique
/// robotique — juste des appels réseau.
///
/// Les noms d'endpoints ci-dessous (state, walk, gesture/play, emergency_stop)
/// sont des conventions proposées : à faire correspondre avec l'API réelle
/// une fois la Couche 2 écrite.
abstract class G1ApiService {
  Stream<RobotState> get stateStream;
  /// Tous les messages WS autres que "state" (play_gesture_result,
  /// arm_gesture_result, sdk_action_result, hand_gesture_result...),
  /// parsés en Map. Utilisé par ProgramRunner pour savoir quand une étape
  /// est vraiment terminée plutôt que de deviner une durée fixe.
  Stream<Map<String, dynamic>> get eventStream;
  Future<List<Gesture>> fetchGestures();
  Future<void> sendWalk({required double forward, required double lateral, required double rotation});
  Future<void> stopWalk();
  /// jambesOn : lecture corps entier (jambes incluses), sort du sport mode.
  /// Exige le robot SUSPENDU (hors sol) — le contrôleur d'équilibre est
  /// désactivé dans ce mode, voir play_motion.py --jambes=on côté robot.
  Future<void> playGesture(String gestureId, {bool jambesOn = false});
  Future<void> playHandGesture(String name, {String? side}); // side: null=deux mains, "left"/"right"=une main
  Future<List<String>> fetchHandGestureNames(); // liste réelle depuis gestes_mains.pkl
  Future<List<SdkAction>> fetchSdkActions();
  Future<void> playSdkAction(String action);
  Future<PreviewStatus> fetchPreviewStatus(String category, String pklFilename, {String camera = 'trois_quarts'});
  Future<void> requestPreviewGeneration(String category, String pklFilename, {String camera = 'trois_quarts'});
  /// URL absolue de la vidéo une fois prête (null si pas de backend, ex: mode démo).
  String? previewVideoUrl(String category, String pklFilename, {String camera = 'trois_quarts'});
  Future<List<ArmGesture>> fetchArmGestures();
  Future<void> playArmGesture(String name);
  Future<void> releaseArmGesture(); // débloque "mains_levees"
  /// URL du flux MJPEG de vision_server.py (port 8080 fixe, séparé de
  /// notre API — lancé à la demande par l'utilisateur, pas un service
  /// permanent). camera: "ugreen" ou "realsense". Null en mode démo.
  String? visionStreamUrl(String camera);
  Future<void> emergencyStop();
  Future<void> startBalancing();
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

  @override
  Future<void> connect() async {
    _channel = WebSocketChannel.connect(Uri.parse('ws://$host:$port/ws'));
    _channel!.stream.listen(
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
      onDone: () => _stateController.add(RobotState.disconnected()),
      onError: (_) => _stateController.add(RobotState.disconnected()),
    );
    await _channel!.ready;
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
  Future<List<SdkAction>> fetchSdkActions() async {
    final uri = Uri.parse('http://$host:$port/sdk_actions');
    final res = await http.get(uri).timeout(const Duration(seconds: 8));
    if (res.statusCode != 200) {
      throw Exception('Le serveur du robot a répondu ${res.statusCode} pour /sdk_actions');
    }
    final List<dynamic> data = jsonDecode(res.body) as List<dynamic>;
    return data.map((e) => SdkAction.fromJson(e as Map<String, dynamic>)).toList();
  }

  @override
  Future<void> playSdkAction(String action) async {
    _send({'type': 'sdk_action', 'action': action});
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
  String? visionStreamUrl(String camera) {
    // Notre propre backend (port principal, plus vision_server.py séparé)
    // — flux léger UGREEN/RealSense sans YOLO, voir simple_camera.py.
    return 'http://$host:$port/camera/stream?source=$camera';
  }

  @override
  Future<void> sendWalk({required double forward, required double lateral, required double rotation}) async {
    _send({'type': 'walk', 'forward': forward, 'lateral': lateral, 'rotation': rotation});
  }

  @override
  Future<void> stopWalk() async => sendWalk(forward: 0, lateral: 0, rotation: 0);

  @override
  Future<void> playGesture(String gestureId, {bool jambesOn = false}) async {
    _send({
      'type': 'play_gesture',
      'gesture_id': gestureId,
      if (jambesOn) 'jambes_on': true,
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

  @override
  Future<void> emergencyStop() async => _send({'type': 'emergency_stop'});

  @override
  Future<void> startBalancing() async => _send({'type': 'start_balancing'});

  @override
  Future<void> setArmsEnabled(bool enabled) async =>
      _send({'type': 'arms_enabled', 'value': enabled});

  @override
  void dispose() {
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
        balancingActive: true,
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
  Future<void> sendWalk({required double forward, required double lateral, required double rotation}) async {}

  @override
  Future<void> stopWalk() async {}

  @override
  Future<void> playGesture(String gestureId, {bool jambesOn = false}) async {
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

  @override
  Future<List<SdkAction>> fetchSdkActions() async {
    await Future.delayed(const Duration(milliseconds: 200));
    return const [
      SdkAction(name: 'damp', label: 'Damp (relâchement doux)', reliable: true),
      SdkAction(name: 'squat_to_standup', label: 'Debout (depuis accroupi)', reliable: true),
      SdkAction(name: 'standup_to_squat', label: "S'accroupir", reliable: true),
      SdkAction(name: 'low_stand', label: 'Position basse', reliable: true),
      SdkAction(name: 'high_stand', label: 'Position haute', reliable: true),
      SdkAction(name: 'zero_torque', label: 'Couple nul', reliable: true),
      SdkAction(name: 'wave_hand', label: 'Salut de la main', reliable: false),
      SdkAction(name: 'wave_hand_turn', label: 'Salut + demi-tour', reliable: false),
      SdkAction(name: 'shake_hand', label: 'Serrer la main', reliable: false),
      SdkAction(name: 'lie_to_standup', label: 'Se relever (allongé)', reliable: true),
    ];
  }

  @override
  Future<void> playSdkAction(String action) async {
    await Future.delayed(const Duration(milliseconds: 200));
    _eventController.add({'type': 'sdk_action_result', 'action': action, 'status': 'envoye'});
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
  Future<void> emergencyStop() async {}

  @override
  Future<void> startBalancing() async {}

  @override
  Future<void> setArmsEnabled(bool enabled) async {}

  @override
  void dispose() {
    _ticker?.cancel();
    _stateController.close();
    _eventController.close();
  }
}
