import 'package:flutter/material.dart';
import '../models/agent_status.dart';
import '../models/robot_state.dart';
import '../services/g1_api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/connection_pulse.dart';

/// Programmes développés pour le robot, lancés depuis l'app plutôt qu'en SSH
/// depuis un PC. Pour l'instant : l'agent vocal G1 i-interim et ses modes.
class ProgramsScreen extends StatefulWidget {
  final G1ApiService api;
  final RobotState state;
  const ProgramsScreen({super.key, required this.api, required this.state});

  @override
  State<ProgramsScreen> createState() => _ProgramsScreenState();
}

class _ProgramsScreenState extends State<ProgramsScreen> {
  AgentStatus? _agent;
  String? _agentBusy; // mode en cours de lancement, ou "stop"
  String? _agentError;

  @override
  void initState() {
    super.initState();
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
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          children: [
            _AgentPanel(
              status: _agent,
              busy: _agentBusy,
              error: _agentError,
              enabled: widget.state.connected,
              onStart: (mode) => _agentAction(mode, () => widget.api.startAgent(mode)),
              onStop: () => _agentAction('stop', widget.api.stopAgent),
              onRefresh: _refreshAgent,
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
