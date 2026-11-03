import 'package:flutter/material.dart';
import '../models/robot_state.dart';
import '../services/g1_api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/connection_pulse.dart';

class HandsScreen extends StatefulWidget {
  final G1ApiService api;
  final RobotState state;
  const HandsScreen({super.key, required this.api, required this.state});

  @override
  State<HandsScreen> createState() => _HandsScreenState();
}

class _HandsScreenState extends State<HandsScreen> {
  late Future<List<String>> _future;
  String? _runningGesture;
  String? _target; // null = deux mains, "left", "right"

  @override
  void initState() {
    super.initState();
    _future = widget.api.fetchHandGestureNames();
  }

  Future<void> _trigger(String name) async {
    setState(() => _runningGesture = name);
    try {
      await widget.api.playHandGesture(name, side: _target);
      // Le séquençage pouce/doigts prend ~4s côté robot (voir
      // hand_control.appliquer_geste) — on laisse le bouton indisponible
      // ce temps-là plutôt que de prétendre que c'est instantané.
      await Future.delayed(const Duration(seconds: 4));
    } finally {
      if (mounted) setState(() => _runningGesture = null);
    }
  }

  /// Libellés FR lisibles pour les noms techniques de gestes_defaut.py.
  String _label(String name) {
    const labels = {
      'ouverte100': 'Grande ouverture',
      'ouverte70': 'Ouverture 70%',
      'ouverte30': 'Ouverture 30%',
      'fermé': 'Poing fermé',
      'fermé_pouce_lever': 'Poing, pouce levé',
      'pointe': 'Pointer (index)',
      'en_v': 'V (victoire)',
      'insulte': 'Majeur seul',
      'telephone': 'Téléphone',
      'spiderman': 'Spiderman',
      'karate': 'Main plate (karaté)',
      'pince': 'Pince (pouce-index)',
      'puit': 'Main en coupe',
    };
    return labels[name] ?? name;
  }

  IconData _icon(String name) {
    const icons = {
      'ouverte100': Icons.pan_tool,
      'ouverte70': Icons.pan_tool,
      'ouverte30': Icons.pan_tool,
      'fermé': Icons.back_hand,
      'fermé_pouce_lever': Icons.thumb_up,
      'pointe': Icons.touch_app,
      'en_v': Icons.back_hand,
      'insulte': Icons.back_hand,
      'telephone': Icons.phone_in_talk,
      'spiderman': Icons.pan_tool,
      'karate': Icons.front_hand,
      'pince': Icons.touch_app,
      'puit': Icons.back_hand,
    };
    return icons[name] ?? Icons.back_hand;
  }

  @override
  Widget build(BuildContext context) {
    final connected = widget.state.connected;
    return CustomScrollView(
      slivers: [
        SliverAppBar(
          floating: true,
          title: const Text('G1 · Mains'),
          actions: [
            Padding(
              padding: const EdgeInsets.only(right: 16),
              child: Center(
                child: ConnectionPulse(
                  status: connected ? LinkStatus.connected : LinkStatus.disconnected,
                  latencyMs: connected ? widget.state.latencyMs : null,
                ),
              ),
            ),
          ],
        ),
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
          sliver: SliverToBoxAdapter(
            child: _TargetSelector(
              value: _target,
              onChanged: (v) => setState(() => _target = v),
            ),
          ),
        ),
        FutureBuilder<List<String>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState != ConnectionState.done) {
              return const SliverFillRemaining(
                child: Center(child: CircularProgressIndicator(color: AppColors.accent)),
              );
            }
            final names = snapshot.data ?? [];
            if (names.isEmpty) {
              return SliverFillRemaining(
                child: Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Text(
                      'Aucun geste de main trouvé. Vérifie gestes_mains.pkl sur le robot.',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ),
                ),
              );
            }
            return SliverPadding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
              sliver: SliverGrid(
                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 5,
                  mainAxisSpacing: 6,
                  crossAxisSpacing: 6,
                  childAspectRatio: 0.85,
                ),
                delegate: SliverChildBuilderDelegate(
                  (context, i) {
                    final name = names[i];
                    final running = _runningGesture == name;
                    final disabled = !connected || _runningGesture != null;
                    return _GestureButton(
                      label: _label(name),
                      icon: _icon(name),
                      running: running,
                      disabled: disabled,
                      onTap: () => _trigger(name),
                    );
                  },
                  childCount: names.length,
                ),
              ),
            );
          },
        ),
      ],
    );
  }
}

class _TargetSelector extends StatelessWidget {
  final String? value; // null, "left", "right"
  final ValueChanged<String?> onChanged;
  const _TargetSelector({required this.value, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    Widget seg(String label, String? v) {
      final selected = value == v;
      return Expanded(
        child: GestureDetector(
          onTap: () => onChanged(v),
          child: Container(
            padding: const EdgeInsets.symmetric(vertical: 10),
            decoration: BoxDecoration(
              color: selected ? AppColors.accent.withValues(alpha: 0.18) : AppColors.surface,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: selected ? AppColors.accent : AppColors.border),
            ),
            alignment: Alignment.center,
            child: Text(
              label,
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: selected ? AppColors.accent : AppColors.textSecondary,
              ),
            ),
          ),
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionEyebrow('Cible'),
        const SizedBox(height: 8),
        Row(
          children: [
            seg('Deux mains', null),
            const SizedBox(width: 8),
            seg('Gauche', 'left'),
            const SizedBox(width: 8),
            seg('Droite', 'right'),
          ],
        ),
      ],
    );
  }
}

class _GestureButton extends StatelessWidget {
  final String label;
  final IconData icon;
  final bool running;
  final bool disabled;
  final VoidCallback onTap;

  const _GestureButton({
    required this.label,
    required this.icon,
    required this.running,
    required this.disabled,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      color: running ? AppColors.accent.withValues(alpha: 0.12) : null,
      child: InkWell(
        onTap: disabled ? null : onTap,
        child: Padding(
          padding: const EdgeInsets.all(6),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (running)
                const SizedBox(
                  width: 14, height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.accent),
                )
              else
                Icon(icon, size: 15,
                    color: disabled ? AppColors.textDim : AppColors.textPrimary),
              const SizedBox(height: 4),
              Text(
                label,
                textAlign: TextAlign.center,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 9,
                  fontWeight: FontWeight.w600,
                  color: disabled ? AppColors.textDim : AppColors.textPrimary,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
