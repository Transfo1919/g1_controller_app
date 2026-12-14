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

  // Pinces (servos sur Arduino, via la Thor) : "ouverte" / "fermee" / null = inconnu.
  Map<String, String?> _grippers = {'gauche': null, 'droite': null};
  String? _gripperBusy; // côté en cours de commande
  String? _gripperError;

  @override
  void initState() {
    super.initState();
    _future = widget.api.fetchHandGestureNames();
    _refreshGrippers();
  }

  Future<void> _refreshGrippers() async {
    try {
      final states = await widget.api.fetchGripperStates();
      if (mounted) setState(() { _grippers = states; _gripperError = null; });
    } catch (e) {
      if (mounted) setState(() => _gripperError = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _setGripper(String side, bool close) async {
    setState(() { _gripperBusy = side; _gripperError = null; });
    try {
      final states = await widget.api.setGripper(side, close: close);
      if (mounted) setState(() => _grippers = states);
    } catch (e) {
      if (mounted) setState(() => _gripperError = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _gripperBusy = null);
    }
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
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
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
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 20, 16, 100),
          sliver: SliverToBoxAdapter(
            child: _GripperPanel(
              states: _grippers,
              busySide: _gripperBusy,
              error: _gripperError,
              enabled: connected,
              onSet: _setGripper,
              onRefresh: _refreshGrippers,
            ),
          ),
        ),
      ],
    );
  }
}

/// Volet Pince : une ligne par pince, ON = serrée, OFF = ouverte.
/// Chaque commande demande un état précis au robot (pas une bascule) et
/// affiche l'état réel renvoyé.
class _GripperPanel extends StatelessWidget {
  final Map<String, String?> states;
  final String? busySide;
  final String? error;
  final bool enabled;
  final void Function(String side, bool close) onSet;
  final VoidCallback onRefresh;

  const _GripperPanel({
    required this.states,
    required this.busySide,
    required this.error,
    required this.enabled,
    required this.onSet,
    required this.onRefresh,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Expanded(child: SectionEyebrow('Pince')),
            IconButton(
              tooltip: 'Relire l\'état',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.refresh, size: 18, color: AppColors.textSecondary),
              onPressed: busySide == null ? onRefresh : null,
            ),
          ],
        ),
        const Text('ON = serrée · OFF = ouverte',
            style: TextStyle(fontSize: 11, color: AppColors.textSecondary)),
        const SizedBox(height: 10),
        for (final side in const ['gauche', 'droite']) ...[
          _GripperRow(
            label: side == 'gauche' ? 'Gauche' : 'Droite',
            state: states[side],
            busy: busySide == side,
            enabled: enabled && busySide == null,
            onOn: () => onSet(side, true),
            onOff: () => onSet(side, false),
          ),
          const SizedBox(height: 8),
        ],
        if (error != null)
          Text(error!, style: const TextStyle(fontSize: 11, color: AppColors.danger)),
      ],
    );
  }
}

class _GripperRow extends StatelessWidget {
  final String label;
  final String? state; // "ouverte", "fermee", null
  final bool busy;
  final bool enabled;
  final VoidCallback onOn;
  final VoidCallback onOff;

  const _GripperRow({
    required this.label,
    required this.state,
    required this.busy,
    required this.enabled,
    required this.onOn,
    required this.onOff,
  });

  @override
  Widget build(BuildContext context) {
    final on = state == 'fermee';
    final off = state == 'ouverte';
    Widget bouton(String texte, bool actif, VoidCallback onTap) {
      return Expanded(
        child: GestureDetector(
          onTap: enabled ? onTap : null,
          child: Container(
            padding: const EdgeInsets.symmetric(vertical: 12),
            decoration: BoxDecoration(
              color: actif ? AppColors.accent.withValues(alpha: 0.18) : AppColors.surface,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: actif ? AppColors.accent : AppColors.border),
            ),
            alignment: Alignment.center,
            child: Text(
              texte,
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w800,
                color: !enabled
                    ? AppColors.textDim
                    : (actif ? AppColors.accent : AppColors.textPrimary),
              ),
            ),
          ),
        ),
      );
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            SizedBox(
              width: 92,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(label, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  busy
                      ? const SizedBox(
                          width: 12, height: 12,
                          child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.accent))
                      : Text(
                          on ? 'serrée' : (off ? 'ouverte' : 'état inconnu'),
                          style: const TextStyle(fontSize: 11, color: AppColors.textSecondary),
                        ),
                ],
              ),
            ),
            bouton('ON', on, onOn),
            const SizedBox(width: 8),
            bouton('OFF', off, onOff),
          ],
        ),
      ),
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
