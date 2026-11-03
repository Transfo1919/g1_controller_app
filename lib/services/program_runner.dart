import 'dart:async';
import '../models/program.dart';
import 'g1_api_service.dart';

enum ProgramRunStatus { idle, running, done, cancelled, error }

class ProgramRunState {
  final ProgramRunStatus status;
  final int currentStepIndex; // -1 si aucune étape en cours
  final String? message;
  const ProgramRunState(this.status, this.currentStepIndex, {this.message});
}

/// Exécute les étapes d'un [Program] dans l'ordre, en attendant le
/// message de résultat correspondant (play_gesture_result,
/// arm_gesture_result, sdk_action_result, hand_gesture_result) avant de
/// passer à l'étape suivante — avec un délai de secours si aucun résultat
/// n'arrive (le backend le garantit normalement, mais un timeout évite de
/// bloquer indéfiniment sur un message perdu).
class ProgramRunner {
  final G1ApiService api;
  final _controller = StreamController<ProgramRunState>.broadcast();
  bool _cancelled = false;
  bool _running = false;

  ProgramRunner(this.api);

  Stream<ProgramRunState> get stateStream => _controller.stream;
  bool get isRunning => _running;

  void cancel() {
    _cancelled = true;
  }

  Future<void> run(Program program) async {
    if (_running) return;
    _running = true;
    _cancelled = false;
    _controller.add(const ProgramRunState(ProgramRunStatus.running, -1));

    for (var i = 0; i < program.steps.length; i++) {
      if (_cancelled) {
        _controller.add(ProgramRunState(ProgramRunStatus.cancelled, i));
        _running = false;
        return;
      }
      final step = program.steps[i];
      _controller.add(ProgramRunState(ProgramRunStatus.running, i, message: step.label));
      try {
        await _runStep(step);
      } catch (e) {
        _controller.add(ProgramRunState(ProgramRunStatus.error, i, message: '${step.label} : $e'));
        _running = false;
        return;
      }
    }

    _running = false;
    _controller.add(const ProgramRunState(ProgramRunStatus.done, -1));
  }

  Future<void> _runStep(ProgramStep step) async {
    switch (step.type) {
      case ProgramStepType.wait:
        await Future.delayed(step.waitDuration ?? const Duration(seconds: 1));
        return;

      case ProgramStepType.gesture:
        final done = _waitForEvent('play_gesture_result', match: (e) => e['gesture_id'] == step.refId);
        await api.playGesture(step.refId!, jambesOn: step.jambesOn);
        await done.timeout(const Duration(seconds: 30), onTimeout: () => {});
        return;

      case ProgramStepType.armGesture:
        final done = _waitForEvent('arm_gesture_result', match: (e) => e['name'] == step.refId);
        await api.playArmGesture(step.refId!);
        await done.timeout(const Duration(seconds: 90), onTimeout: () => {});
        return;

      case ProgramStepType.handGesture:
        final done = _waitForEvent('hand_gesture_result');
        await api.playHandGesture(step.refId!);
        await done.timeout(const Duration(seconds: 15), onTimeout: () => {});
        return;

      case ProgramStepType.sdkAction:
        final done = _waitForEvent('sdk_action_result', match: (e) => e['action'] == step.refId);
        await api.playSdkAction(step.refId!);
        await done.timeout(const Duration(seconds: 15), onTimeout: () => {});
        return;
    }
  }

  Future<Map<String, dynamic>> _waitForEvent(String type, {bool Function(Map<String, dynamic>)? match}) {
    return api.eventStream.firstWhere((e) => e['type'] == type && (match == null || match(e)));
  }

  void dispose() {
    _controller.close();
  }
}
