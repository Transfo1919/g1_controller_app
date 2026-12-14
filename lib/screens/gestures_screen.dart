import 'package:flutter/material.dart';
import '../models/arm_gesture.dart';
import '../models/gesture.dart';
import '../models/robot_state.dart';
import '../services/g1_api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/connection_pulse.dart';
import 'gesture_preview_screen.dart';

class GesturesScreen extends StatefulWidget {
  final G1ApiService api;
  final RobotState state;
  const GesturesScreen({super.key, required this.api, required this.state});

  @override
  State<GesturesScreen> createState() => _GesturesScreenState();
}

class _GesturesScreenState extends State<GesturesScreen> {
  late Future<List<Gesture>> _gesturesFuture;
  late Future<List<ArmGesture>> _armFuture;
  String? _playingId;
  bool _armGestureHeld = false; // "mains_levees" en cours, en attente de relâchement

  @override
  void initState() {
    super.initState();
    _gesturesFuture = widget.api.fetchGestures();
    _armFuture = widget.api.fetchArmGestures();
  }

  Future<void> _play(Gesture g) async {
    setState(() => _playingId = g.id);
    try {
      await widget.api.playGesture(g.id);
    } finally {
      if (mounted) setState(() => _playingId = null);
    }
  }

  Future<void> _playArm(ArmGesture g) async {
    setState(() => _playingId = 'arm:${g.name}');
    if (g.interactive) setState(() => _armGestureHeld = true);
    try {
      await widget.api.playArmGesture(g.name);
      if (!g.interactive) await Future.delayed(const Duration(seconds: 2));
      // Pour "mains_levees" : la commande WS revient tout de suite (elle
      // ne fait qu'envoyer), le geste réel reste tenu côté robot jusqu'à
      // _releaseArm() ou 60s — _armGestureHeld reste vrai jusque-là.
    } finally {
      if (mounted && !g.interactive) setState(() => _playingId = null);
    }
  }

  Future<void> _releaseArm() async {
    await widget.api.releaseArmGesture();
    if (mounted) setState(() {
      _armGestureHeld = false;
      _playingId = null;
    });
  }

  String _sourceLabel(GestureSource s) {
    switch (s) {
      case GestureSource.phmr:
        return 'PromptHMR';
      case GestureSource.gmr:
        return 'GMR';
      case GestureSource.manuel:
        return 'Manuel';
    }
  }

  @override
  Widget build(BuildContext context) {
    return CustomScrollView(
      slivers: [
        SliverAppBar(
          floating: true,
          title: const Text('G1 · Gestes'),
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
        ),
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 100),
          sliver: SliverList(
            delegate: SliverChildListDelegate([
              // --- Gestes .pkl, groupés par catégorie (sous-dossier réel du robot) ---
              FutureBuilder<List<Gesture>>(
                future: _gesturesFuture,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const Padding(
                      padding: EdgeInsets.symmetric(vertical: 40),
                      child: Center(child: CircularProgressIndicator(color: AppColors.accent)),
                    );
                  }
                  final gestures = snapshot.data ?? [];
                  if (gestures.isEmpty) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 24),
                      child: Text(
                        'Aucun geste importé sur le robot pour le moment.',
                        textAlign: TextAlign.center,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    );
                  }
                  final byCategory = <String, List<Gesture>>{};
                  for (final g in gestures) {
                    byCategory.putIfAbsent(g.category, () => []).add(g);
                  }
                  final categories = byCategory.keys.toList()..sort();
                  return Column(
                    children: categories.map((cat) {
                      final items = byCategory[cat]!;
                      return _CategorySection(
                        title: cat,
                        count: items.length,
                        children: items.map((g) {
                          return Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: _GestureCard(
                              gesture: g,
                              sourceLabel: _sourceLabel(g.source),
                              isPlaying: _playingId == g.id,
                              canPlay: widget.state.connected && _playingId == null,
                              onPreview: () => Navigator.of(context).push(
                                MaterialPageRoute(builder: (_) => GesturePreviewScreen(gesture: g, api: widget.api)),
                              ),
                              onPlay: () => _play(g),
                            ),
                          );
                        }).toList(),
                      );
                    }).toList(),
                  );
                },
              ),

              const SizedBox(height: 8),


              // --- Gestes haut niveau (G1ArmActionClient) ---
              FutureBuilder<List<ArmGesture>>(
                future: _armFuture,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const SizedBox.shrink();
                  }
                  final gestures = snapshot.data ?? [];
                  if (gestures.isEmpty) return const SizedBox.shrink();
                  return _CategorySection(
                    title: 'Gestes haut niveau (salutations, câlin...)',
                    count: gestures.length,
                    initiallyExpanded: false,
                    children: [
                      if (_armGestureHeld)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: SizedBox(
                            width: double.infinity,
                            child: FilledButton.icon(
                              style: FilledButton.styleFrom(backgroundColor: AppColors.accent),
                              onPressed: _releaseArm,
                              icon: const Icon(Icons.pan_tool_outlined, size: 16),
                              label: const Text('Relâcher les bras (mains levées)'),
                            ),
                          ),
                        ),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: gestures.map((g) {
                          final playing = _playingId == 'arm:${g.name}';
                          final disabled = !widget.state.connected ||
                              (_playingId != null && !playing) ||
                              _armGestureHeld;
                          return OutlinedButton.icon(
                            onPressed: disabled ? null : () => _playArm(g),
                            icon: playing
                                ? const SizedBox(width: 12, height: 12,
                                    child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.accent))
                                : Icon(g.interactive ? Icons.back_hand_outlined : Icons.play_arrow, size: 16),
                            label: Text(g.label, style: const TextStyle(fontSize: 12)),
                          );
                        }).toList(),
                      ),
                    ],
                  );
                },
              ),
            ]),
          ),
        ),
      ],
    );
  }
}

/// Section dépliable par catégorie — évite le défilement continu, on
/// ouvre seulement la catégorie qu'on veut parcourir.
class _CategorySection extends StatelessWidget {
  final String title;
  final int count;
  final List<Widget> children;
  final bool initiallyExpanded;

  const _CategorySection({
    required this.title,
    required this.count,
    required this.children,
    this.initiallyExpanded = false,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          initiallyExpanded: initiallyExpanded,
          tilePadding: const EdgeInsets.symmetric(horizontal: 14),
          childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 12),
          title: Row(
            children: [
              Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
              Text('$count', style: const TextStyle(fontFamily: 'monospace', fontSize: 12, color: AppColors.textDim)),
            ],
          ),
          children: children,
        ),
      ),
    );
  }
}

class _GestureCard extends StatelessWidget {
  final Gesture gesture;
  final String sourceLabel;
  final bool isPlaying;
  final bool canPlay;
  final VoidCallback onPreview;
  final VoidCallback onPlay;

  const _GestureCard({
    required this.gesture,
    required this.sourceLabel,
    required this.isPlaying,
    required this.canPlay,
    required this.onPreview,
    required this.onPlay,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onPreview,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _Thumbnail(gesture: gesture),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 12, 8, 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(gesture.name, style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 4),
                    Text(
                      '$sourceLabel · ${gesture.duration.inSeconds}s',
                      style: const TextStyle(fontFamily: 'monospace', fontSize: 11, color: AppColors.textDim),
                    ),
                    if (gesture.tags.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: gesture.tags.map((t) => _Tag(t)).toList(),
                      ),
                    ],
                    const SizedBox(height: 10),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        onPressed: canPlay ? onPlay : null,
                        style: FilledButton.styleFrom(
                          backgroundColor: isPlaying
                              ? AppColors.accent.withValues(alpha: 0.18)
                              : null,
                          padding: const EdgeInsets.symmetric(vertical: 10),
                        ),
                        icon: isPlaying
                            ? SizedBox(
                                width: 14, height: 14,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: AppColors.accent,
                                ),
                              )
                            : const Icon(Icons.play_arrow, size: 18),
                        label: Text(
                          isPlaying
                              ? 'En cours sur le robot…'
                              : 'Rejouer sur le G1',
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Thumbnail extends StatelessWidget {
  final Gesture gesture;
  const _Thumbnail({required this.gesture});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 96,
      height: 128,
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppColors.surfaceElevated, AppColors.bg],
        ),
      ),
      child: Stack(
        alignment: Alignment.center,
        children: [
          const Icon(Icons.accessibility_new, color: AppColors.textDim, size: 32),
          const Positioned(
            bottom: 6,
            child: Icon(Icons.smart_display_outlined, size: 16, color: AppColors.textDim),
          ),
        ],
      ),
    );
  }
}

class _Tag extends StatelessWidget {
  final String label;
  const _Tag(this.label);

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: AppColors.surfaceElevated,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppColors.border),
      ),
      child: Text(label, style: const TextStyle(fontSize: 10, color: AppColors.textSecondary)),
    );
  }
}
