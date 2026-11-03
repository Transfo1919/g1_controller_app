import 'package:flutter/material.dart';
import '../models/arm_gesture.dart';
import '../models/gesture.dart';
import '../models/program.dart';
import '../models/sdk_action.dart';
import '../services/g1_api_service.dart';
import '../services/program_store.dart';
import '../theme/app_theme.dart';

class ProgramEditorScreen extends StatefulWidget {
  final G1ApiService api;
  final Program? existing; // null = nouveau programme

  const ProgramEditorScreen({super.key, required this.api, this.existing});

  @override
  State<ProgramEditorScreen> createState() => _ProgramEditorScreenState();
}

class _ProgramEditorScreenState extends State<ProgramEditorScreen> {
  late final TextEditingController _nameController;
  late List<ProgramStep> _steps;
  final _store = ProgramStore();

  late Future<List<Gesture>> _gesturesFuture;
  late Future<List<ArmGesture>> _armFuture;
  late Future<List<String>> _handFuture;
  late Future<List<SdkAction>> _sdkFuture;

  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.existing?.name ?? '');
    _steps = List.of(widget.existing?.steps ?? const []);
    _gesturesFuture = widget.api.fetchGestures();
    _armFuture = widget.api.fetchArmGestures();
    _handFuture = widget.api.fetchHandGestureNames();
    _sdkFuture = widget.api.fetchSdkActions();
  }

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  void _addStep(ProgramStep step) {
    setState(() => _steps.add(step));
  }

  Future<void> _save() async {
    final name = _nameController.text.trim();
    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Donne un nom au programme')),
      );
      return;
    }
    if (_steps.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Ajoute au moins une étape')),
      );
      return;
    }
    setState(() => _saving = true);
    final program = Program(
      id: widget.existing?.id ?? DateTime.now().microsecondsSinceEpoch.toString(),
      name: name,
      steps: _steps,
    );
    await _store.upsert(program);
    if (mounted) Navigator.of(context).pop(true);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.existing == null ? 'Nouveau programme' : 'Modifier le programme'),
        actions: [
          IconButton(
            onPressed: _saving ? null : _save,
            icon: _saving
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.check),
            tooltip: 'Enregistrer',
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
              child: TextField(
                controller: _nameController,
                decoration: const InputDecoration(
                  labelText: 'Nom du programme',
                  hintText: 'Ex : Accueil visiteur',
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Align(
                alignment: Alignment.centerLeft,
                child: SectionEyebrow('Étapes (${_steps.length})'),
              ),
            ),
            Expanded(
              child: _steps.isEmpty
                  ? const _EmptySteps()
                  : ReorderableListView.builder(
                      padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
                      itemCount: _steps.length,
                      onReorder: (oldIndex, newIndex) {
                        setState(() {
                          if (newIndex > oldIndex) newIndex -= 1;
                          final item = _steps.removeAt(oldIndex);
                          _steps.insert(newIndex, item);
                        });
                      },
                      itemBuilder: (context, index) {
                        final step = _steps[index];
                        return Card(
                          key: ValueKey('$index-${step.label}-${step.refId}'),
                          margin: const EdgeInsets.symmetric(vertical: 4),
                          child: ListTile(
                            leading: Icon(_iconFor(step.type), color: AppColors.accent),
                            title: Text(step.label),
                            subtitle: step.jambesOn ? const Text('Corps entier (jambes)') : null,
                            trailing: IconButton(
                              icon: const Icon(Icons.close, size: 20, color: AppColors.textSecondary),
                              onPressed: () => setState(() => _steps.removeAt(index)),
                            ),
                          ),
                        );
                      },
                    ),
            ),
            const Divider(height: 1),
            SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: FilledButton.icon(
                  onPressed: () => _openStepPicker(context),
                  icon: const Icon(Icons.add),
                  label: const Text('Ajouter une étape'),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  IconData _iconFor(ProgramStepType type) => switch (type) {
        ProgramStepType.gesture => Icons.gesture,
        ProgramStepType.armGesture => Icons.front_hand_outlined,
        ProgramStepType.handGesture => Icons.back_hand_outlined,
        ProgramStepType.sdkAction => Icons.settings_outlined,
        ProgramStepType.wait => Icons.timer_outlined,
      };

  void _openStepPicker(BuildContext context) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (sheetContext) => DraggableScrollableSheet(
        initialChildSize: 0.85,
        minChildSize: 0.5,
        maxChildSize: 0.95,
        expand: false,
        builder: (context, scrollController) => _StepPicker(
          scrollController: scrollController,
          gesturesFuture: _gesturesFuture,
          armFuture: _armFuture,
          handFuture: _handFuture,
          sdkFuture: _sdkFuture,
          onPick: (step) {
            _addStep(step);
            Navigator.of(sheetContext).pop();
          },
        ),
      ),
    );
  }
}

class _EmptySteps extends StatelessWidget {
  const _EmptySteps();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.playlist_add, size: 40, color: AppColors.textDim),
            const SizedBox(height: 12),
            Text(
              'Aucune étape pour l\'instant.\nAjoute un geste, une action, ou une pause.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
        ),
      ),
    );
  }
}

class _StepPicker extends StatefulWidget {
  final ScrollController scrollController;
  final Future<List<Gesture>> gesturesFuture;
  final Future<List<ArmGesture>> armFuture;
  final Future<List<String>> handFuture;
  final Future<List<SdkAction>> sdkFuture;
  final void Function(ProgramStep) onPick;

  const _StepPicker({
    required this.scrollController,
    required this.gesturesFuture,
    required this.armFuture,
    required this.handFuture,
    required this.sdkFuture,
    required this.onPick,
  });

  @override
  State<_StepPicker> createState() => _StepPickerState();
}

class _StepPickerState extends State<_StepPicker> with SingleTickerProviderStateMixin {
  late final TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 5, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        const SizedBox(height: 8),
        Container(width: 40, height: 4, decoration: BoxDecoration(
          color: AppColors.border, borderRadius: BorderRadius.circular(2))),
        const SizedBox(height: 8),
        TabBar(
          controller: _tabController,
          isScrollable: true,
          labelColor: AppColors.accent,
          unselectedLabelColor: AppColors.textSecondary,
          indicatorColor: AppColors.accent,
          tabs: const [
            Tab(text: 'Gestes'),
            Tab(text: 'Bras'),
            Tab(text: 'Mains'),
            Tab(text: 'Actions'),
            Tab(text: 'Attente'),
          ],
        ),
        Expanded(
          child: TabBarView(
            controller: _tabController,
            children: [
              _GestureList(future: widget.gesturesFuture, onPick: widget.onPick),
              _ArmGestureList(future: widget.armFuture, onPick: widget.onPick),
              _HandGestureList(future: widget.handFuture, onPick: widget.onPick),
              _SdkActionList(future: widget.sdkFuture, onPick: widget.onPick),
              _WaitPicker(onPick: widget.onPick),
            ],
          ),
        ),
      ],
    );
  }
}

class _GestureList extends StatelessWidget {
  final Future<List<Gesture>> future;
  final void Function(ProgramStep) onPick;
  const _GestureList({required this.future, required this.onPick});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<Gesture>>(
      future: future,
      builder: (context, snap) {
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        final items = snap.data!;
        if (items.isEmpty) return const Center(child: Text('Aucun geste disponible', style: TextStyle(color: AppColors.textSecondary)));
        return ListView.builder(
          padding: const EdgeInsets.symmetric(vertical: 8),
          itemCount: items.length,
          itemBuilder: (context, i) {
            final g = items[i];
            return ListTile(
              leading: const Icon(Icons.gesture, color: AppColors.accent),
              title: Text(g.name),
              subtitle: Text('${g.category} · ${g.duration.inSeconds}s'),
              onTap: () => onPick(ProgramStep(
                type: ProgramStepType.gesture,
                refId: g.id,
                label: g.name,
              )),
            );
          },
        );
      },
    );
  }
}

class _ArmGestureList extends StatelessWidget {
  final Future<List<ArmGesture>> future;
  final void Function(ProgramStep) onPick;
  const _ArmGestureList({required this.future, required this.onPick});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<ArmGesture>>(
      future: future,
      builder: (context, snap) {
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        final items = snap.data!;
        return ListView.builder(
          padding: const EdgeInsets.symmetric(vertical: 8),
          itemCount: items.length,
          itemBuilder: (context, i) {
            final g = items[i];
            return ListTile(
              leading: const Icon(Icons.front_hand_outlined, color: AppColors.accent),
              title: Text(g.label),
              subtitle: g.interactive ? const Text('Interactif — maintient la pose') : null,
              onTap: () => onPick(ProgramStep(
                type: ProgramStepType.armGesture,
                refId: g.name,
                label: g.label,
              )),
            );
          },
        );
      },
    );
  }
}

class _HandGestureList extends StatelessWidget {
  final Future<List<String>> future;
  final void Function(ProgramStep) onPick;
  const _HandGestureList({required this.future, required this.onPick});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<String>>(
      future: future,
      builder: (context, snap) {
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        final items = snap.data!;
        return ListView.builder(
          padding: const EdgeInsets.symmetric(vertical: 8),
          itemCount: items.length,
          itemBuilder: (context, i) {
            final name = items[i];
            return ListTile(
              leading: const Icon(Icons.back_hand_outlined, color: AppColors.accent),
              title: Text(name),
              onTap: () => onPick(ProgramStep(
                type: ProgramStepType.handGesture,
                refId: name,
                label: 'Main : $name',
              )),
            );
          },
        );
      },
    );
  }
}

class _SdkActionList extends StatelessWidget {
  final Future<List<SdkAction>> future;
  final void Function(ProgramStep) onPick;
  const _SdkActionList({required this.future, required this.onPick});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<SdkAction>>(
      future: future,
      builder: (context, snap) {
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        final items = snap.data!;
        return ListView.builder(
          padding: const EdgeInsets.symmetric(vertical: 8),
          itemCount: items.length,
          itemBuilder: (context, i) {
            final a = items[i];
            return ListTile(
              leading: Icon(Icons.settings_outlined,
                  color: a.reliable ? AppColors.accent : AppColors.textDim),
              title: Text(a.label),
              subtitle: a.reliable ? null : const Text('Déclenchement non garanti sur tous les firmwares'),
              onTap: () => onPick(ProgramStep(
                type: ProgramStepType.sdkAction,
                refId: a.name,
                label: a.label,
              )),
            );
          },
        );
      },
    );
  }
}

class _WaitPicker extends StatelessWidget {
  final void Function(ProgramStep) onPick;
  const _WaitPicker({required this.onPick});

  static const _presets = [1, 2, 3, 5, 10, 15, 30];

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Wrap(
        spacing: 10,
        runSpacing: 10,
        children: _presets
            .map((s) => OutlinedButton(
                  onPressed: () => onPick(ProgramStep.wait(Duration(seconds: s))),
                  child: Text('${s}s'),
                ))
            .toList(),
      ),
    );
  }
}
