import 'package:flutter/material.dart';
import '../theme/app_theme.dart';

enum LinkStatus { connected, connecting, disconnected }

/// L'élément signature de l'app : un point qui pulse quand le lien WiFi
/// avec le G1 est actif, accompagné de la latence. Repris dans les 3 écrans
/// pour que l'état de connexion soit toujours visible, jamais cliqué à part.
class ConnectionPulse extends StatefulWidget {
  final LinkStatus status;
  final int? latencyMs;

  const ConnectionPulse({super.key, required this.status, this.latencyMs});

  @override
  State<ConnectionPulse> createState() => _ConnectionPulseState();
}

class _ConnectionPulseState extends State<ConnectionPulse>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1400),
  )..repeat();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Color get _color {
    switch (widget.status) {
      case LinkStatus.connected:
        return AppColors.ok;
      case LinkStatus.connecting:
        return AppColors.accent;
      case LinkStatus.disconnected:
        return AppColors.textDim;
    }
  }

  String get _label {
    switch (widget.status) {
      case LinkStatus.connected:
        return widget.latencyMs != null ? '${widget.latencyMs}ms' : 'LIÉ';
      case LinkStatus.connecting:
        return 'LIAISON...';
      case LinkStatus.disconnected:
        return 'HORS LIGNE';
    }
  }

  @override
  Widget build(BuildContext context) {
    final animate = widget.status != LinkStatus.disconnected;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        AnimatedBuilder(
          animation: _controller,
          builder: (context, _) {
            final t = animate ? _controller.value : 0.0;
            return SizedBox(
              width: 14,
              height: 14,
              child: Stack(
                alignment: Alignment.center,
                children: [
                  if (animate)
                    Opacity(
                      opacity: (1 - t).clamp(0.0, 1.0),
                      child: Container(
                        width: 14 * (0.4 + t),
                        height: 14 * (0.4 + t),
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: _color.withValues(alpha: 0.5),
                        ),
                      ),
                    ),
                  Container(
                    width: 7,
                    height: 7,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: _color,
                    ),
                  ),
                ],
              ),
            );
          },
        ),
        const SizedBox(width: 6),
        Text(
          _label,
          style: TextStyle(
            fontFamily: 'monospace',
            fontSize: 11,
            fontWeight: FontWeight.w600,
            letterSpacing: 0.5,
            color: _color,
          ),
        ),
      ],
    );
  }
}
