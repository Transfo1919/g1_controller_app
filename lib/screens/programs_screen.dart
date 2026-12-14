import 'package:flutter/material.dart';
import '../models/agent_status.dart';
import '../models/program.dart';
import '../models/robot_state.dart';
import '../services/g1_api_service.dart';
import '../services/program_runner.dart';
import '../services/program_store.dart';
import '../theme/app_theme.dart';
import '../widgets/connection_pulse.dart';
import 'program_editor_screen.dart';

class ProgramsScreen extends StatefulWidget {
  final G1ApiService api;
  final RobotState state;
  const ProgramsScreen({super.key, required this.api, required this.state});

  @override
  State<ProgramsScreen> createState() => _ProgramsScreenState();
}

class _ProgramsScreenState extends State<ProgramsScreen> {
  final _store = ProgramStore();
  late ProgramRunner _runner;
  List<Program> _programs = [];
  bool _loading = true;
  String? _runningProgramId;
  ProgramRunState? _runState;
  AgentStatus? _agent;
  String? _agentBusy; // mode en cours de lancement, ou "stop"
  String? _agentError;

  @override
  void initState() {
    super.initState();
    _runner = ProgramRunner(widget.api);
    _runner.stateStream.listen((s) {
      if (!mounted) return;
      setState(() {
        _runState = s;
        if (s.status == ProgramRunStatus.done ||
            s.status == ProgramRunStatus.cancelled ||
            s.status == ProgramRunStatus.error) {
          _runningProgramId = null;
        }
      });
    });
    _load();
    _refreshAgent();
  }

  Future<void> _refreshAgent() async {
    try {
      final a = await widget.api.fetchAgentStatus();
      if (mounted) setState(() { _agent = a; _agentError = null; });
    } catch (e) {
      if (mounted) setState(() => _agentError = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _agentAction(String busy, Future<AgentStatus> Function() action) async {
    setState(() { _agentBusy = busy; _agentError = null; });
    try {
      final a = await action();
      if (mounted) setState(() => _agent = a);
    } catch (e) {
      if (mounted) setState(() => _agentError = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _agentBusy = null);
    }
  }

  @override
  void dispose() {
    _runner.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final programs = await _store.loadAll();
    if (!mounted) return;
    setState(() {
      _programs = programs;
      _loading = false;
    });
  }

  Future<void> _run(Program program) async {
    if (_runner.isRunning) return;
    setState(() => _runningProgramId = program.id);
    await _runner.run(program);
  }

  void _stop() {
    _runner.cancel();
  }

  Future<void> _delete(Program program) async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: AppColors.surfaceElevated,
        title: const Text('Supprimer ce programme ?'),
        content: Text('"${program.name}" sera définitivement supprimé.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Supprimer', style: TextStyle(color: AppColors.danger)),
          ),
        ],
      ),
    );
    if (confirm == true) {
      await _store.delete(program.id);
      _load();
    }
  }

  Future<void> _openEditor({Program? existing}) async {
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => ProgramEditorScreen(api: widget.api, existing: existing)),
    );
    if (saved == true) _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Programmes'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 16),
            child: ConnectionPulse(
              status: widget.state.connected ? LinkStatus.connected : LinkStatus.disconnected,
              latencyMs: widget.state.connected ? widget.state.latencyMs : null,
            ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openEditor(),
        icon: const Icon(Icons.add),
        label: const Text('Nouveau'),
      ),
      body: SafeArea(
        child: Column(
          children: [
            if (_runningProgramId != null) _RunBanner(state: _runState, onStop: _stop),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
              child: _AgentPanel(
                status: _agent,
                busy: _agentBusy,
                error: _agentError,
                enabled: widget.state.connected,
                onStart: (mode) => _agentAction(mode, () => widget.api.startAgent(mode)),
                onStop: () => _agentAction('stop', widget.api.stopAgent),
                onRefresh: _refreshAgent,
              ),
            ),
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 16, 16, 0),
              child: Align(alignment: Alignment.centerLeft, child: SectionEyebrow('Programmes')),
            ),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _programs.isEmpty
                      ? _EmptyState(onCreate: () => _openEditor())
                      : ListView.builder(
                          padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
                          itemCount: _programs.length,
                          itemBuilder: (context, i) {
                            final p = _programs[i];
                            final isRunningThis = _runningProgramId == p.id;
                            return Card(
                              margin: const EdgeInsets.only(bottom: 10),
                              child: ListTile(
                                contentPadding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
                                title: Text(p.name, style: Theme.of(context).textTheme.titleMedium),
                                subtitle: Text(
                                  '${p.steps.length} étape${p.steps.length > 1 ? 's' : ''} · '
                                  '${p.steps.map((s) => s.label).take(3).join(' → ')}'
                                  '${p.steps.length > 3 ? '…' : ''}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                                trailing: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      icon: const Icon(Icons.edit_outlined, size: 20, color: AppColors.textSecondary),
                                      onPressed: _runner.isRunning ? null : () => _openEditor(existing: p),
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.delete_outline, size: 20, color: AppColors.textSecondary),
                                      onPressed: _runner.isRunning ? null : () => _delete(p),
                                    ),
                                    IconButton.filled(
                                      icon: Icon(isRunningThis ? Icons.hourglass_top : Icons.play_arrow),
                                      style: IconButton.styleFrom(
                                        backgroundColor: isRunningThis ? AppColors.textDim : AppColors.accent,
                                        foregroundColor: AppColors.bg,
                                      ),
                                      onPressed: (!widget.state.connected || _runner.isRunning) ? null : () => _run(p),
                                    ),
                                  ],
                                ),
                              ),
                            );
                          },
                        ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Agent vocal G1 i-interim (main.py) : un bouton par mode, et Arrêter.
class _AgentPanel extends StatelessWidget {
  final AgentStatus? status;
  final String? busy;
  final String? error;
  final bool enabled;
  final void Function(String mode) onStart;
  final VoidCallback onStop;
  final VoidCallback onRefresh;

  const _AgentPanel({
    required this.status,
    required this.busy,
    required this.error,
    required this.enabled,
    required this.onStart,
    required this.onStop,
    required this.onRefresh,
  });

  @override
  Widget build(BuildContext context) {
    final modes = status?.modes ?? AgentStatus.defaultModes;
    final active = status?.active ?? false;
    final libre = enabled && busy == null;
    final etat = status == null
        ? 'état inconnu'
        : active
            ? 'En marche : ${modes[status!.mode] ?? status!.mode ?? 'mode par défaut'}'
            : 'Arrêté';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Expanded(child: SectionEyebrow('Agent G1 i-interim')),
            IconButton(
              tooltip: 'Relire l\'état',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.refresh, size: 18, color: AppColors.textSecondary),
              onPressed: busy == null ? onRefresh : null,
            ),
          ],
        ),
        Row(
          children: [
            Icon(Icons.circle, size: 9, color: active ? AppColors.accent : AppColors.textDim),
            const SizedBox(width: 6),
            Text(etat, style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            for (final e in modes.entries) ...[
              Expanded(
                child: _ModeButton(
                  label: e.value,
                  running: active && status?.mode == e.key,
                  busy: busy == e.key,
                  onTap: (libre && !active) ? () => onStart(e.key) : null,
                ),
              ),
              if (e.key != modes.keys.last) const SizedBox(width: 8),
            ],
          ],
        ),
        const SizedBox(height: 8),
        SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            onPressed: (libre && active) ? onStop : null,
            style: OutlinedButton.styleFrom(foregroundColor: AppColors.danger),
            icon: busy == 'stop'
                ? const SizedBox(
                    width: 14, height: 14,
                    child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.danger))
                : const Icon(Icons.stop, size: 18),
            label: const Text('Arrêter l\'agent'),
          ),
        ),
        if (error != null) ...[
          const SizedBox(height: 6),
          Text(error!, style: const TextStyle(fontSize: 11, color: AppColors.danger)),
        ],
      ],
    );
  }
}

class _ModeButton extends StatelessWidget {
  final String label;
  final bool running;
  final bool busy;
  final VoidCallback? onTap;

  const _ModeButton({required this.label, required this.running, required this.busy, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final actif = running || busy;
    return GestureDetector(
      onTap: onTap,
      child: Container(
        height: 64,
        padding: const EdgeInsets.symmetric(horizontal: 8),
        decoration: BoxDecoration(
          color: actif ? AppColors.accent.withValues(alpha: 0.18) : AppColors.surface,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: actif ? AppColors.accent : AppColors.border),
        ),
        alignment: Alignment.center,
        child: busy
            ? const SizedBox(
                width: 16, height: 16,
                child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.accent))
            : Text(
                label,
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w800,
                  color: actif
                      ? AppColors.accent
                      : (onTap == null ? AppColors.textDim : AppColors.textPrimary),
                ),
              ),
      ),
    );
  }
}

class _RunBanner extends StatelessWidget {
  final ProgramRunState? state;
  final VoidCallback onStop;
  const _RunBanner({required this.state, required this.onStop});

  @override
  Widget build(BuildContext context) {
    final msg = state?.message ?? 'En cours...';
    return Container(
      width: double.infinity,
      color: AppColors.accent.withValues(alpha: 0.12),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Row(
        children: [
          const SizedBox(
            width: 16, height: 16,
            child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.accent),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text('Étape ${(state?.currentStepIndex ?? 0) + 1} — $msg',
                style: const TextStyle(color: AppColors.accent, fontWeight: FontWeight.w600, fontSize: 13)),
          ),
          TextButton(
            onPressed: onStop,
            style: TextButton.styleFrom(foregroundColor: AppColors.danger),
            child: const Text('Arrêter'),
          ),
        ],
      ),
    );
  }
}

class _EmptyState extends StatelessWidget {
  final VoidCallback onCreate;
  const _EmptyState({required this.onCreate});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.playlist_play, size: 48, color: AppColors.textDim),
            const SizedBox(height: 16),
            Text('Aucun programme', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            const Text(
              'Un programme enchaîne plusieurs gestes, actions et pauses\n'
              'en une seule commande — pratique pour une routine d\'accueil.',
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textSecondary, fontSize: 13),
            ),
            const SizedBox(height: 20),
            FilledButton.icon(
              onPressed: onCreate,
              icon: const Icon(Icons.add),
              label: const Text('Créer un programme'),
            ),
          ],
        ),
      ),
    );
  }
}
