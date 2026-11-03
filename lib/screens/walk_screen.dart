import 'dart:async';
import 'package:flutter/material.dart';
import '../models/robot_state.dart';
import '../services/g1_api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/connection_pulse.dart';
import '../widgets/mjpeg_view.dart';

class WalkScreen extends StatefulWidget {
  final G1ApiService api;
  final RobotState state;
  const WalkScreen({super.key, required this.api, required this.state});

  @override
  State<WalkScreen> createState() => _WalkScreenState();
}

/// Homme-mort : tant qu'un bouton est tenu, la consigne est renvoyée toutes
/// les [_resendPeriod]. Le daemon walk_control.py côté robot arrête la
/// marche s'il ne reçoit plus rien depuis 0.4 s — donc un "stop" perdu
/// (WiFi, app tuée) ne laisse jamais le robot marcher.
const _resendPeriod = Duration(milliseconds: 100);

class _WalkScreenState extends State<WalkScreen> with WidgetsBindingObserver {
  double _forward = 0;
  double _lateral = 0;
  double _rotation = 0;
  String _camera = 'ugreen'; // 'ugreen' ou 'realsense' — voir vision_server.py
  Timer? _resendTimer;

  bool get _moving => _forward != 0 || _lateral != 0 || _rotation != 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Appel entrant, écran verrouillé, retour à l'accueil : un doigt
    // peut rester "tenu" sans que onTapUp n'arrive jamais.
    if (state != AppLifecycleState.resumed && _moving) _stop();
  }

  @override
  void didUpdateWidget(covariant WalkScreen old) {
    super.didUpdateWidget(old);
    // build() suit didUpdateWidget : pas besoin de setState ici.
    if (!widget.state.connected && _resendTimer != null) _halt(updateUi: false);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _halt(updateUi: false);
    super.dispose();
  }

  void _send() {
    widget.api.sendWalk(forward: _forward, lateral: _lateral, rotation: _rotation);
  }

  void _apply() {
    _send();
    _resendTimer ??= Timer.periodic(_resendPeriod, (_) => _send());
  }

  /// Coupe la répétition et envoie l'arrêt explicite (le watchdog robot
  /// reste le filet si ce message-là se perd).
  void _halt({bool updateUi = true}) {
    _resendTimer?.cancel();
    _resendTimer = null;
    _forward = 0;
    _lateral = 0;
    _rotation = 0;
    if (updateUi && mounted) setState(() {});
    widget.api.stopWalk();
  }

  void _stop() => _halt();

  @override
  Widget build(BuildContext context) {
    final enabled = widget.state.connected;
    return OrientationBuilder(
      builder: (context, orientation) {
        return Scaffold(
          extendBodyBehindAppBar: orientation == Orientation.landscape,
          appBar: orientation == Orientation.portrait ? _buildAppBar() : null,
          body: orientation == Orientation.portrait
              ? _PortraitLayout(
                  enabled: enabled,
                  state: widget.state,
                  api: widget.api,
                  camera: _camera,
                  onSwitchCamera: () => setState(() => _camera = _camera == 'ugreen' ? 'realsense' : 'ugreen'),
                  forward: _forward, lateral: _lateral, rotation: _rotation,
                  onForward: () { setState(() => _forward = 1); _apply(); },
                  onBackward: () { setState(() => _forward = -1); _apply(); },
                  onLeft: () { setState(() => _lateral = 1); _apply(); },
                  onRight: () { setState(() => _lateral = -1); _apply(); },
                  onRotateLeft: () { setState(() => _rotation = 1); _apply(); },
                  onRotateRight: () { setState(() => _rotation = -1); _apply(); },
                  onRelease: _stop,
                  onEmergencyStop: widget.api.emergencyStop,
                )
              : _LandscapeLayout(
                  enabled: enabled,
                  state: widget.state,
                  api: widget.api,
                  camera: _camera,
                  onSwitchCamera: () => setState(() => _camera = _camera == 'ugreen' ? 'realsense' : 'ugreen'),
                  onForward: () { setState(() => _forward = 1); _apply(); },
                  onBackward: () { setState(() => _forward = -1); _apply(); },
                  onLeft: () { setState(() => _lateral = 1); _apply(); },
                  onRight: () { setState(() => _lateral = -1); _apply(); },
                  onRotateLeft: () { setState(() => _rotation = 1); _apply(); },
                  onRotateRight: () { setState(() => _rotation = -1); _apply(); },
                  onRelease: _stop,
                  onEmergencyStop: widget.api.emergencyStop,
                ),
        );
      },
    );
  }

  PreferredSizeWidget _buildAppBar() {
    return AppBar(
      title: const Text('G1 · Marche'),
      actions: [
        Padding(
          padding: const EdgeInsets.only(right: 16),
          child: Center(
            child: ConnectionPulse(
              status: widget.state.connected ? LinkStatus.connected : LinkStatus.disconnected,
              latencyMs: widget.state.connected ? widget.state.latencyMs : null,
            ),
          ),
        ),
      ],
    );
  }
}

/// Vue caméra — flux MJPEG de vision_server.py (UGREEN ou RealSense).
/// Ce serveur est lancé à la demande par l'utilisateur, pas un service
/// permanent — le placeholder d'erreur de MjpegView couvre le cas où il
/// n'est pas démarré.
class _CameraView extends StatelessWidget {
  final G1ApiService api;
  final String camera; // 'ugreen' ou 'realsense'
  final VoidCallback onSwitchCamera;
  final BorderRadius? borderRadius;

  const _CameraView({
    required this.api,
    required this.camera,
    required this.onSwitchCamera,
    this.borderRadius,
  });

  @override
  Widget build(BuildContext context) {
    final url = api.visionStreamUrl(camera);
    return ClipRRect(
      borderRadius: borderRadius ?? BorderRadius.zero,
      child: Container(
        color: Colors.black,
        child: Stack(
          fit: StackFit.expand,
          children: [
            if (url != null)
              MjpegView(url: url)
            else
              const Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.videocam_off_outlined, color: AppColors.textDim, size: 32),
                    SizedBox(height: 8),
                    Text('Pas de backend connecté', style: TextStyle(color: AppColors.textDim, fontSize: 12)),
                  ],
                ),
              ),
            Positioned(
              top: 6, right: 6,
              child: GestureDetector(
                onTap: onSwitchCamera,
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  decoration: BoxDecoration(
                    color: Colors.black.withValues(alpha: 0.5),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.switch_video_outlined, color: Colors.white, size: 16),
                      const SizedBox(width: 6),
                      Text(
                        camera == 'ugreen' ? 'UGREEN' : 'RealSense',
                        style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// PORTRAIT — layout actuel conservé, caméra ajoutée au centre.
// ---------------------------------------------------------------------------
class _PortraitLayout extends StatelessWidget {
  final bool enabled;
  final RobotState state;
  final G1ApiService api;
  final String camera;
  final VoidCallback onSwitchCamera;
  final double forward, lateral, rotation;
  final VoidCallback onForward, onBackward, onLeft, onRight, onRotateLeft, onRotateRight, onRelease;
  final Future<void> Function() onEmergencyStop;

  const _PortraitLayout({
    required this.enabled,
    required this.state,
    required this.api,
    required this.camera,
    required this.onSwitchCamera,
    required this.forward, required this.lateral, required this.rotation,
    required this.onForward, required this.onBackward,
    required this.onLeft, required this.onRight,
    required this.onRotateLeft, required this.onRotateRight,
    required this.onRelease,
    required this.onEmergencyStop,
  });

  @override
  Widget build(BuildContext context) {
    return CustomScrollView(
      slivers: [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 100),
          sliver: SliverList(
            delegate: SliverChildListDelegate([
              if (!enabled)
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        const Icon(Icons.link_off, color: AppColors.textDim),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            "Pas de liaison avec le robot — connecte-toi d'abord pour piloter la marche.",
                            style: Theme.of(context).textTheme.bodyMedium,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              const SizedBox(height: 8),

              // --- Caméra centrale ---
              AspectRatio(
                aspectRatio: 4 / 3,
                child: Container(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.border),
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: _CameraView(
                    api: api,
                    camera: camera,
                    onSwitchCamera: onSwitchCamera,
                  ),
                ),
              ),
              const SizedBox(height: 20),

              const SectionEyebrow('Vecteur de déplacement'),
              const SizedBox(height: 12),
              _VectorReadout(forward: forward, lateral: lateral, rotation: rotation),
              const SizedBox(height: 24),
              Center(
                child: _DPad(
                  enabled: enabled,
                  onForward: onForward, onBackward: onBackward,
                  onLeft: onLeft, onRight: onRight,
                  onRelease: onRelease,
                ),
              ),
              const SizedBox(height: 24),
              const SectionEyebrow('Rotation'),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: _HoldButton(
                      enabled: enabled, icon: Icons.rotate_left, label: 'Gauche',
                      onHold: onRotateLeft, onRelease: onRelease,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _HoldButton(
                      enabled: enabled, icon: Icons.rotate_right, label: 'Droite',
                      onHold: onRotateRight, onRelease: onRelease,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: enabled ? onRelease : null,
                  icon: const Icon(Icons.stop_circle_outlined),
                  label: const Text('Stop marche'),
                ),
              ),
              const SizedBox(height: 12),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(backgroundColor: AppColors.danger, foregroundColor: Colors.white),
                  onPressed: enabled ? () => onEmergencyStop() : null,
                  icon: const Icon(Icons.warning_amber_rounded),
                  label: const Text("ARRÊT D'URGENCE"),
                ),
              ),
            ]),
          ),
        ),
      ],
    );
  }
}

// ---------------------------------------------------------------------------
// PAYSAGE — caméra plein écran en fond, contrôles en overlay semi-
// transparent : déplacement + rotation à gauche, infos/urgence en haut.
// ---------------------------------------------------------------------------
class _LandscapeLayout extends StatelessWidget {
  final bool enabled;
  final RobotState state;
  final G1ApiService api;
  final String camera;
  final VoidCallback onSwitchCamera;
  final VoidCallback onForward, onBackward, onLeft, onRight, onRotateLeft, onRotateRight, onRelease;
  final Future<void> Function() onEmergencyStop;

  const _LandscapeLayout({
    required this.enabled,
    required this.state,
    required this.api,
    required this.camera,
    required this.onSwitchCamera,
    required this.onForward, required this.onBackward,
    required this.onLeft, required this.onRight,
    required this.onRotateLeft, required this.onRotateRight,
    required this.onRelease,
    required this.onEmergencyStop,
  });

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        // Caméra plein écran, en fond
        _CameraView(
          api: api,
          camera: camera,
          onSwitchCamera: onSwitchCamera,
        ),

        // Voile sombre léger pour garder les contrôles lisibles sur un
        // flux clair, sans cacher l'image.
        Container(color: Colors.black.withValues(alpha: 0.15)),

        // Barre du haut : connexion + arrêt d'urgence, semi-transparente
        Positioned(
          top: 0, left: 0, right: 0,
          child: SafeArea(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Row(
                children: [
                  _GlassPanel(
                    child: ConnectionPulse(
                      status: state.connected ? LinkStatus.connected : LinkStatus.disconnected,
                      latencyMs: state.connected ? state.latencyMs : null,
                    ),
                  ),
                  const Spacer(),
                  _GlassPanel(
                    padding: EdgeInsets.zero,
                    child: IconButton(
                      onPressed: enabled ? () => onEmergencyStop() : null,
                      icon: const Icon(Icons.warning_amber_rounded, color: AppColors.danger),
                      tooltip: "Arrêt d'urgence",
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),

        // Déplacement + rotation, groupés à gauche
        Positioned(
          left: 16,
          top: 0, bottom: 0,
          child: SafeArea(
            child: Center(
              child: _GlassPanel(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    _DPad(
                      enabled: enabled, compact: true,
                      onForward: onForward, onBackward: onBackward,
                      onLeft: onLeft, onRight: onRight,
                      onRelease: onRelease,
                    ),
                    const SizedBox(height: 14),
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        _HoldIconButton(
                          enabled: enabled, icon: Icons.rotate_left,
                          onHold: onRotateLeft, onRelease: onRelease,
                        ),
                        const SizedBox(width: 10),
                        _HoldIconButton(
                          enabled: enabled, icon: Icons.rotate_right,
                          onHold: onRotateRight, onRelease: onRelease,
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),

        if (!enabled)
          Center(
            child: _GlassPanel(
              child: Text(
                'Pas de liaison — connecte-toi pour piloter',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
            ),
          ),
      ],
    );
  }
}

/// Panneau translucide type HUD — même traitement visuel partout en
/// paysage pour que les contrôles restent lisibles sur un flux vidéo
/// changeant, sans cacher l'image derrière.
class _GlassPanel extends StatelessWidget {
  final Widget child;
  final EdgeInsets padding;
  const _GlassPanel({required this.child, this.padding = const EdgeInsets.all(10)});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: AppColors.surface.withValues(alpha: 0.55),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border.withValues(alpha: 0.6)),
      ),
      child: child,
    );
  }
}

class _VectorReadout extends StatelessWidget {
  final double forward, lateral, rotation;
  const _VectorReadout({required this.forward, required this.lateral, required this.rotation});

  Widget _cell(String label, double value) {
    final active = value != 0;
    return Expanded(
      child: Column(
        children: [
          Text(label, style: const TextStyle(fontSize: 11, color: AppColors.textDim, letterSpacing: 1)),
          const SizedBox(height: 4),
          Text(
            value.toStringAsFixed(1),
            style: TextStyle(
              fontFamily: 'monospace',
              fontSize: 20,
              fontWeight: FontWeight.w700,
              color: active ? AppColors.info : AppColors.textSecondary,
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 16),
        child: Row(
          children: [
            _cell('AVANT/AR', forward),
            _cell('LATÉRAL', lateral),
            _cell('ROTATION', rotation),
          ],
        ),
      ),
    );
  }
}

class _DPad extends StatelessWidget {
  final bool enabled;
  final bool compact;
  final VoidCallback onForward, onBackward, onLeft, onRight, onRelease;
  const _DPad({
    required this.enabled,
    this.compact = false,
    required this.onForward,
    required this.onBackward,
    required this.onLeft,
    required this.onRight,
    required this.onRelease,
  });

  @override
  Widget build(BuildContext context) {
    final size = compact ? 48.0 : 64.0;
    final iconSize = compact ? 22.0 : 28.0;
    final gap = compact ? 6.0 : 10.0;

    Widget arrow(IconData icon, VoidCallback onHold) {
      return GestureDetector(
        onTapDown: enabled ? (_) => onHold() : null,
        onTapUp: enabled ? (_) => onRelease() : null,
        onTapCancel: enabled ? onRelease : null,
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            color: AppColors.surfaceElevated,
            borderRadius: BorderRadius.circular(size / 4),
            border: Border.all(color: AppColors.border),
          ),
          child: Icon(icon, size: iconSize, color: enabled ? AppColors.textPrimary : AppColors.textDim),
        ),
      );
    }

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        arrow(Icons.keyboard_arrow_up, onForward),
        SizedBox(height: gap),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            arrow(Icons.keyboard_arrow_left, onLeft),
            SizedBox(width: gap),
            SizedBox(
              width: size,
              height: size,
              child: const Icon(Icons.circle, size: 8, color: AppColors.textDim),
            ),
            SizedBox(width: gap),
            arrow(Icons.keyboard_arrow_right, onRight),
          ],
        ),
        SizedBox(height: gap),
        arrow(Icons.keyboard_arrow_down, onBackward),
      ],
    );
  }
}

class _HoldButton extends StatelessWidget {
  final bool enabled;
  final IconData icon;
  final String label;
  final VoidCallback onHold, onRelease;
  const _HoldButton({
    required this.enabled,
    required this.icon,
    required this.label,
    required this.onHold,
    required this.onRelease,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTapDown: enabled ? (_) => onHold() : null,
      onTapUp: enabled ? (_) => onRelease() : null,
      onTapCancel: enabled ? onRelease : null,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 16),
        decoration: BoxDecoration(
          color: AppColors.surfaceElevated,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: AppColors.border),
        ),
        child: Column(
          children: [
            Icon(icon, color: enabled ? AppColors.textPrimary : AppColors.textDim),
            const SizedBox(height: 4),
            Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
          ],
        ),
      ),
    );
  }
}

/// Version compacte (icône seule, sans libellé) pour le HUD paysage.
class _HoldIconButton extends StatelessWidget {
  final bool enabled;
  final IconData icon;
  final VoidCallback onHold, onRelease;
  const _HoldIconButton({
    required this.enabled,
    required this.icon,
    required this.onHold,
    required this.onRelease,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTapDown: enabled ? (_) => onHold() : null,
      onTapUp: enabled ? (_) => onRelease() : null,
      onTapCancel: enabled ? onRelease : null,
      child: Container(
        width: 48, height: 48,
        decoration: BoxDecoration(
          color: AppColors.surfaceElevated,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: AppColors.border),
        ),
        child: Icon(icon, size: 20, color: enabled ? AppColors.textPrimary : AppColors.textDim),
      ),
    );
  }
}
