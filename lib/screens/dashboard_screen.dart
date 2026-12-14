import 'package:flutter/material.dart';
import '../models/camera_info.dart';
import '../models/g1_joints.dart';
import '../models/hand_state.dart';
import '../models/robot_state.dart';
import '../services/g1_api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/connection_pulse.dart';
import '../widgets/mjpeg_view.dart';

class DashboardScreen extends StatelessWidget {
  final G1ApiService api;
  final RobotState state;

  const DashboardScreen({super.key, required this.api, required this.state});

  @override
  Widget build(BuildContext context) {
    return CustomScrollView(
      slivers: [
        SliverAppBar(
          floating: true,
          title: const Text('G1 · Dashboard'),
          actions: [
            Padding(
              padding: const EdgeInsets.only(right: 16),
              child: Center(
                child: ConnectionPulse(
                  status: state.connected ? LinkStatus.connected : LinkStatus.disconnected,
                  latencyMs: state.connected ? state.latencyMs : null,
                ),
              ),
            ),
          ],
        ),
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 100),
          sliver: SliverList(
            delegate: SliverChildListDelegate([
              _BatteryCard(percent: state.batteryPercent),
              const SizedBox(height: 12),
              _StatusChipCard(
                label: 'Mode',
                value: state.mode,
                icon: Icons.smart_toy_outlined,
                fullWidth: true,
              ),
              const SizedBox(height: 12),
              _StatusChipCard(
                label: 'Bras',
                value: state.armsEnabled ? 'Contrôle actif' : 'Verrouillés',
                icon: Icons.pan_tool_outlined,
                highlight: state.armsEnabled,
                fullWidth: true,
              ),
              const SizedBox(height: 12),
              _CamerasCard(api: api),
              const SizedBox(height: 24),
              const SectionEyebrow('Articulations des bras (14 DoF)'),
              const SizedBox(height: 10),
              if (state.jointTempsC.isEmpty)
                const _EmptyTelemetry()
              else
                _JointsByZone(temps: state.jointTempsC),
              const SizedBox(height: 24),
              const SectionEyebrow('Mains (Inspire RH56E2 · Modbus)'),
              const SizedBox(height: 10),
              if (state.leftHand == null && state.rightHand == null)
                const _EmptyTelemetry()
              else
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: _HandCard(label: 'Gauche', hand: state.leftHand),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _HandCard(label: 'Droite', hand: state.rightHand),
                    ),
                  ],
                ),
              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.danger,
                    foregroundColor: Colors.white,
                  ),
                  onPressed: state.connected ? api.emergencyStop : null,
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

class _BatteryCard extends StatelessWidget {
  final double? percent;
  const _BatteryCard({required this.percent});

  Color get _color {
    if (percent == null) return AppColors.textDim;
    if (percent! > 40) return AppColors.ok;
    if (percent! > 15) return AppColors.accent;
    return AppColors.danger;
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            Icon(percent == null ? Icons.battery_unknown : Icons.battery_charging_full,
                color: _color, size: 28),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const SectionEyebrow('Batterie'),
                  const SizedBox(height: 6),
                  if (percent != null)
                    ClipRRect(
                      borderRadius: BorderRadius.circular(4),
                      child: LinearProgressIndicator(
                        value: (percent! / 100).clamp(0, 1),
                        minHeight: 6,
                        backgroundColor: AppColors.surfaceElevated,
                        color: _color,
                      ),
                    )
                  else
                    const Text(
                      'Source indisponible sur ce firmware',
                      style: TextStyle(fontSize: 11, color: AppColors.textDim),
                    ),
                ],
              ),
            ),
            const SizedBox(width: 14),
            Text(
              percent != null ? '${percent!.toStringAsFixed(0)}%' : '—',
              style: TextStyle(
                fontFamily: 'monospace',
                fontSize: 20,
                fontWeight: FontWeight.w700,
                color: _color,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _StatusChipCard extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;
  final bool highlight;
  final bool fullWidth;

  const _StatusChipCard({
    required this.label,
    required this.value,
    required this.icon,
    this.highlight = false,
    this.fullWidth = false,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          mainAxisSize: fullWidth ? MainAxisSize.max : MainAxisSize.min,
          children: [
            Icon(icon, size: 20, color: highlight ? AppColors.ok : AppColors.textSecondary),
            const SizedBox(width: 10),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SectionEyebrow(label),
                const SizedBox(height: 2),
                Text(value, style: Theme.of(context).textTheme.titleMedium),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// Affiche les 14 articulations des bras du G1, groupées par bras
/// (jambe G/D, taille, bras G/D) dans des sections dépliables — même
/// niveau de détail que l'app Unitree Explore, plutôt qu'une liste plate.
class _JointsByZone extends StatelessWidget {
  final Map<String, double> temps;
  const _JointsByZone({required this.temps});

  Color _tempColor(double t) {
    if (t < 45) return AppColors.ok;
    if (t < 60) return AppColors.accent;
    return AppColors.danger;
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: const [JointZone.brasGauche, JointZone.brasDroit].map((zone) {
        final joints = g1Joints.where((j) => j.zone == zone).toList();
        final values = joints
            .map((j) => temps[j.name])
            .whereType<double>()
            .toList();
        final maxTemp = values.isEmpty
            ? null
            : values.reduce((a, b) => a > b ? a : b);

        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          clipBehavior: Clip.antiAlias,
          child: Theme(
            data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
            child: ExpansionTile(
              tilePadding: const EdgeInsets.symmetric(horizontal: 14),
              childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 10),
              title: Row(
                children: [
                  Expanded(
                    child: Text(zone.label, style: Theme.of(context).textTheme.titleMedium),
                  ),
                  Text(
                    '${joints.length} art.',
                    style: const TextStyle(fontSize: 11, color: AppColors.textDim),
                  ),
                  const SizedBox(width: 10),
                  if (maxTemp != null)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: _tempColor(maxTemp).withValues(alpha: 0.15),
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: Text(
                        '${maxTemp.toStringAsFixed(0)}°C max',
                        style: TextStyle(
                          fontFamily: 'monospace',
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: _tempColor(maxTemp),
                        ),
                      ),
                    ),
                ],
              ),
              children: joints.map((j) {
                final t = temps[j.name];
                return Padding(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(j.label, style: Theme.of(context).textTheme.bodyMedium),
                      ),
                      Text(
                        j.name,
                        style: const TextStyle(
                          fontFamily: 'monospace',
                          fontSize: 10,
                          color: AppColors.textDim,
                        ),
                      ),
                      const SizedBox(width: 10),
                      SizedBox(
                        width: 52,
                        child: Text(
                          t != null ? '${t.toStringAsFixed(0)}°C' : '—',
                          textAlign: TextAlign.right,
                          style: TextStyle(
                            fontFamily: 'monospace',
                            fontWeight: FontWeight.w700,
                            color: t != null ? _tempColor(t) : AppColors.textDim,
                          ),
                        ),
                      ),
                    ],
                  ),
                );
              }).toList(),
            ),
          ),
        );
      }).toList(),
    );
  }
}

class _EmptyTelemetry extends StatelessWidget {
  const _EmptyTelemetry();

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Row(
          children: [
            const Icon(Icons.sensors_off, color: AppColors.textDim),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Aucune donnée de télémétrie reçue pour le moment.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Carte d'une main RH56E2 : actionneurs (angle/force/courant/temp/erreur
/// par DOF) + résumé tactile par zone (bout/pulpe/paume).
class _HandCard extends StatelessWidget {
  final String label;
  final HandTelemetry? hand;
  const _HandCard({required this.label, required this.hand});

  Color _tempColor(double t) {
    if (t < 45) return AppColors.ok;
    if (t < 60) return AppColors.accent;
    return AppColors.danger;
  }

  Color _tactileColor(double p) {
    if (p < 20) return AppColors.textDim;
    if (p < 60) return AppColors.info;
    return AppColors.accent;
  }

  @override
  Widget build(BuildContext context) {
    if (hand == null) {
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SectionEyebrow(label),
              const SizedBox(height: 8),
              const Text('Pas de donnée', style: TextStyle(color: AppColors.textDim, fontSize: 12)),
            ],
          ),
        ),
      );
    }
    final h = hand!;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: SectionEyebrow(label)),
                if (h.hasAnyError)
                  const Icon(Icons.error_outline, size: 16, color: AppColors.danger)
                else
                  Text(
                    '${h.maxTempC.toStringAsFixed(0)}°C',
                    style: TextStyle(
                      fontFamily: 'monospace',
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: _tempColor(h.maxTempC),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            // Actionneurs par DOF
            ...h.actuators.map((a) => Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Row(
                    children: [
                      Expanded(
                        flex: 3,
                        child: Text(
                          a.dof.label,
                          style: const TextStyle(fontSize: 11, color: AppColors.textSecondary),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      if (a.hasError)
                        const Icon(Icons.warning_amber_rounded, size: 12, color: AppColors.danger)
                      else ...[
                        SizedBox(
                          width: 34,
                          child: Text(
                            a.angleDeg.toStringAsFixed(0), // échelle 0-1000, pas des degrés
                            textAlign: TextAlign.right,
                            style: const TextStyle(fontFamily: 'monospace', fontSize: 10, color: AppColors.textDim),
                          ),
                        ),
                        SizedBox(
                          width: 40,
                          child: Text(
                            '${a.forceN.toStringAsFixed(1)}N',
                            textAlign: TextAlign.right,
                            style: const TextStyle(fontFamily: 'monospace', fontSize: 10, color: AppColors.info),
                          ),
                        ),
                      ],
                    ],
                  ),
                )),
            if (h.tactile.isNotEmpty) ...[
              const SizedBox(height: 6),
              const Divider(height: 1),
              const SizedBox(height: 8),
              const Text('TOUCHER', style: TextStyle(fontSize: 9, letterSpacing: 1.5, color: AppColors.textDim)),
              const SizedBox(height: 6),
              ...h.tactile.map((t) => Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Row(
                    children: [
                      SizedBox(
                        width: 60,
                        child: Text(
                          t.fingerLabel,
                          style: const TextStyle(fontSize: 10, color: AppColors.textSecondary),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      Expanded(
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(3),
                          child: LinearProgressIndicator(
                            value: (t.intensityPercent / 100).clamp(0, 1),
                            minHeight: 5,
                            backgroundColor: AppColors.surfaceElevated,
                            color: _tactileColor(t.intensityPercent),
                          ),
                        ),
                      ),
                    ],
                  ),
                )),
            ],
          ],
        ),
      ),
    );
  }
}

/// Caméras du robot (toutes sur la Thor). Aucune n'est affichée par défaut :
/// le flux ne tourne que quand on en choisit une, et s'arrête quand on la
/// referme (la Thor relâche alors la caméra).
class _CamerasCard extends StatefulWidget {
  final G1ApiService api;
  const _CamerasCard({required this.api});

  @override
  State<_CamerasCard> createState() => _CamerasCardState();
}

class _CamerasCardState extends State<_CamerasCard> {
  List<CameraInfo>? _cameras;
  String? _error;
  String? _selected;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _error = null);
    try {
      final cams = await widget.api.fetchCameras();
      if (!mounted) return;
      setState(() => _cameras = cams);
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final url = _selected == null ? null : widget.api.visionStreamUrl(_selected!);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Expanded(child: SectionEyebrow('Caméras')),
                IconButton(
                  visualDensity: VisualDensity.compact,
                  tooltip: 'Actualiser',
                  icon: const Icon(Icons.refresh, size: 18, color: AppColors.textSecondary),
                  onPressed: _load,
                ),
              ],
            ),
            if (_error != null)
              Text(_error!, style: const TextStyle(color: AppColors.danger, fontSize: 12))
            else if (_cameras == null)
              const LinearProgressIndicator(minHeight: 2)
            else
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final c in _cameras!)
                    ChoiceChip(
                      label: Text(c.plugged ? c.label : '${c.label} (débranchée)'),
                      selected: _selected == c.name,
                      onSelected: c.plugged
                          ? (on) => setState(() => _selected = on ? c.name : null)
                          : null,
                    ),
                ],
              ),
            if (_selected != null) ...[
              const SizedBox(height: 12),
              ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: AspectRatio(
                  aspectRatio: 4 / 3,
                  child: Container(
                    color: AppColors.bg,
                    child: url == null
                        ? const Center(
                            child: Text('Pas de flux en mode démo',
                                style: TextStyle(color: AppColors.textDim, fontSize: 12)),
                          )
                        : MjpegView(url: url, fit: BoxFit.contain),
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
