import 'package:flutter/material.dart';
import 'models/robot_state.dart';
import 'screens/dashboard_screen.dart';
import 'screens/gestures_screen.dart';
import 'screens/hands_screen.dart';
import 'screens/programs_screen.dart';
import 'screens/walk_screen.dart';
import 'services/g1_api_service.dart';
import 'theme/app_theme.dart';

void main() => runApp(const G1ControllerApp());

class G1ControllerApp extends StatelessWidget {
  const G1ControllerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'G1 Controller',
      debugShowCheckedModeBanner: false,
      theme: g1Theme,
      home: const ConnectScreen(),
    );
  }
}

class ConnectScreen extends StatefulWidget {
  const ConnectScreen({super.key});
  @override
  State<ConnectScreen> createState() => _ConnectScreenState();
}

class _ConnectScreenState extends State<ConnectScreen> {
  final _hostController = TextEditingController(text: '192.168.1.171');
  bool _connecting = false;
  String? _error;

  Future<void> _connect({required bool demo}) async {
    setState(() { _connecting = true; _error = null; });
    final api = demo ? G1ApiService.demo() : G1ApiService.live(_hostController.text);
    try {
      await api.connect().timeout(const Duration(seconds: 6));
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => AppShell(api: api)),
      );
    } catch (e) {
      setState(() => _error = 'Connexion impossible : $e');
    } finally {
      if (mounted) setState(() => _connecting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Icon(Icons.smart_toy_outlined, size: 56, color: AppColors.accent),
              const SizedBox(height: 12),
              Text('G1 Controller', style: Theme.of(context).textTheme.headlineSmall, textAlign: TextAlign.center),
              const SizedBox(height: 4),
              const Text(
                'Contrôle du robot via WiFi',
                textAlign: TextAlign.center,
                style: TextStyle(color: AppColors.textSecondary, fontSize: 13),
              ),
              const SizedBox(height: 32),
              TextField(
                controller: _hostController,
                decoration: const InputDecoration(
                  labelText: 'IP du serveur robot',
                  hintText: '192.168.1.171',
                  helperText: 'Port API 8090 (caméras incluses, un seul port)',
                ),
              ),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: _connecting ? null : () => _connect(demo: false),
                icon: _connecting
                    ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.wifi),
                label: Text(_connecting ? 'Connexion...' : 'Se connecter'),
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _connecting ? null : () => _connect(demo: true),
                icon: const Icon(Icons.play_circle_outline),
                label: const Text('Mode démo (sans robot)'),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(_error!, style: const TextStyle(color: AppColors.danger, fontSize: 12)),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class AppShell extends StatefulWidget {
  final G1ApiService api;
  const AppShell({super.key, required this.api});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _tab = 0;
  RobotState _state = RobotState.disconnected();

  @override
  void initState() {
    super.initState();
    widget.api.stateStream.listen((s) {
      if (mounted) setState(() => _state = s);
    });
  }

  @override
  void dispose() {
    widget.api.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final screens = [
      DashboardScreen(api: widget.api, state: _state),
      WalkScreen(api: widget.api, state: _state),
      GesturesScreen(api: widget.api, state: _state),
      HandsScreen(api: widget.api, state: _state),
      ProgramsScreen(api: widget.api, state: _state),
    ];

    return Scaffold(
      body: IndexedStack(index: _tab, children: screens),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Dashboard'),
          NavigationDestination(icon: Icon(Icons.directions_walk), label: 'Marche'),
          NavigationDestination(icon: Icon(Icons.gesture), label: 'Gestes'),
          NavigationDestination(icon: Icon(Icons.back_hand_outlined), selectedIcon: Icon(Icons.back_hand), label: 'Mains'),
          NavigationDestination(icon: Icon(Icons.playlist_play_outlined), selectedIcon: Icon(Icons.playlist_play), label: 'Programmes'),
        ],
      ),
    );
  }
}
