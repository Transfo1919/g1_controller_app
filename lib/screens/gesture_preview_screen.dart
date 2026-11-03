import 'dart:async';
import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';
import '../models/gesture.dart';
import '../models/preview_status.dart';
import '../services/g1_api_service.dart';
import '../theme/app_theme.dart';

/// Prévisualisation d'un geste : vraie vidéo rendue par simulation MuJoCo
/// côté robot (voir robot_backend/render_gesture_video.py), pas un
/// graphique ni une vidéo bidon. Générée à la demande la première fois
/// (peut prendre du temps), puis mise en cache côté robot — instantanée
/// ensuite. Les jambes ne bougent jamais dans le rendu, exactement comme
/// sur le robot réel (play_motion.py ne les pilote jamais).
class GesturePreviewScreen extends StatefulWidget {
  final Gesture gesture;
  final G1ApiService api;
  const GesturePreviewScreen({super.key, required this.gesture, required this.api});

  @override
  State<GesturePreviewScreen> createState() => _GesturePreviewScreenState();
}

enum _PreviewState { checking, notGenerated, generating, ready, error }

const _cameraLabels = {
  'face': 'Face',
  'trois_quarts': '3/4',
  'profil': 'Profil',
  'dessus': 'Dessus',
};

class _GesturePreviewScreenState extends State<GesturePreviewScreen> {
  _PreviewState _state = _PreviewState.checking;
  VideoPlayerController? _controller;
  Timer? _pollTimer;
  String _camera = 'trois_quarts';

  @override
  void initState() {
    super.initState();
    _checkStatus();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _controller?.dispose();
    super.dispose();
  }

  void _onCameraChanged(String? value) {
    if (value == null || value == _camera) return;
    _pollTimer?.cancel();
    _controller?.dispose();
    _controller = null;
    setState(() {
      _camera = value;
      _state = _PreviewState.checking;
    });
    _checkStatus();
  }

  Future<void> _checkStatus() async {
    try {
      final status = await widget.api.fetchPreviewStatus(
        widget.gesture.category, widget.gesture.pklFilename, camera: _camera,
      );
      if (!mounted) return;
      if (status.ready) {
        _initPlayer();
      } else if (status.generating) {
        setState(() => _state = _PreviewState.generating);
        _startPolling();
      } else {
        setState(() => _state = _PreviewState.notGenerated);
      }
    } catch (_) {
      if (mounted) setState(() => _state = _PreviewState.error);
    }
  }

  Future<void> _generate() async {
    setState(() => _state = _PreviewState.generating);
    try {
      await widget.api.requestPreviewGeneration(
        widget.gesture.category, widget.gesture.pklFilename, camera: _camera,
      );
      _startPolling();
    } catch (_) {
      if (mounted) setState(() => _state = _PreviewState.error);
    }
  }

  void _startPolling() {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(const Duration(seconds: 3), (_) async {
      final status = await widget.api.fetchPreviewStatus(
        widget.gesture.category, widget.gesture.pklFilename, camera: _camera,
      );
      if (!mounted) return;
      if (status.ready) {
        _pollTimer?.cancel();
        _initPlayer();
      } else if (!status.generating) {
        // Ni prêt ni en cours : la génération s'est terminée sans succès
        // côté serveur (voir logs uvicorn pour l'erreur exacte) — on
        // arrête de sonder plutôt que de tourner en boucle indéfiniment.
        _pollTimer?.cancel();
        setState(() => _state = _PreviewState.error);
      }
    });
  }

  void _initPlayer() {
    final url = widget.api.previewVideoUrl(
      widget.gesture.category, widget.gesture.pklFilename, camera: _camera,
    );
    if (url == null) {
      setState(() => _state = _PreviewState.error);
      return;
    }
    final controller = VideoPlayerController.networkUrl(Uri.parse(url));
    controller.initialize().then((_) {
      if (!mounted) return;
      setState(() {
        _controller = controller;
        _state = _PreviewState.ready;
      });
      controller.setLooping(true);
      controller.play();
    }).catchError((_) {
      if (mounted) setState(() => _state = _PreviewState.error);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.gesture.name)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              const SectionEyebrow('Angle de caméra'),
              const Spacer(),
              DropdownButton<String>(
                value: _camera,
                dropdownColor: AppColors.surfaceElevated,
                underline: const SizedBox.shrink(),
                style: const TextStyle(color: AppColors.textPrimary, fontSize: 13),
                items: _cameraLabels.entries
                    .map((e) => DropdownMenuItem(value: e.key, child: Text(e.value)))
                    .toList(),
                onChanged: _onCameraChanged,
              ),
            ],
          ),
          const SizedBox(height: 8),
          AspectRatio(
            aspectRatio: 3 / 4,
            child: Container(
              decoration: BoxDecoration(
                color: AppColors.surfaceElevated,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: AppColors.border),
              ),
              clipBehavior: Clip.antiAlias,
              child: _buildBody(),
            ),
          ),
          const SizedBox(height: 8),
          const Text(
            'Rendu simulé (MuJoCo) — bras et taille uniquement, comme sur le '
            'robot réel : les jambes restent au contrôleur d\'équilibre embarqué.',
            style: TextStyle(fontSize: 11, color: AppColors.textDim),
          ),
          const SizedBox(height: 20),
          const SectionEyebrow('Fichier source'),
          const SizedBox(height: 6),
          Text(widget.gesture.pklFilename,
              style: const TextStyle(fontFamily: 'monospace', color: AppColors.textPrimary)),
          const SizedBox(height: 16),
          const SectionEyebrow('Durée'),
          const SizedBox(height: 6),
          Text('${widget.gesture.duration.inSeconds} secondes',
              style: Theme.of(context).textTheme.bodyMedium),
          if (widget.gesture.tags.isNotEmpty) ...[
            const SizedBox(height: 16),
            const SectionEyebrow('Tags'),
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: widget.gesture.tags
                  .map((t) => Chip(
                        label: Text(t, style: const TextStyle(fontSize: 11)),
                        backgroundColor: AppColors.surfaceElevated,
                        side: const BorderSide(color: AppColors.border),
                      ))
                  .toList(),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildBody() {
    switch (_state) {
      case _PreviewState.checking:
        return const Center(child: CircularProgressIndicator(color: AppColors.accent));

      case _PreviewState.notGenerated:
        return Center(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.videocam_outlined, size: 40, color: AppColors.textDim),
                const SizedBox(height: 12),
                const Text(
                  'Pas encore de vidéo générée',
                  style: TextStyle(color: AppColors.textSecondary, fontSize: 13),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 4),
                const Text(
                  'Premier rendu MuJoCo : peut prendre un moment, mis en cache ensuite',
                  style: TextStyle(color: AppColors.textDim, fontSize: 11),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  onPressed: _generate,
                  icon: const Icon(Icons.movie_creation_outlined, size: 18),
                  label: const Text("Générer l'aperçu"),
                ),
              ],
            ),
          ),
        );

      case _PreviewState.generating:
        return const Center(
          child: Padding(
            padding: EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                CircularProgressIndicator(color: AppColors.accent),
                SizedBox(height: 16),
                Text(
                  'Rendu en cours sur le robot…',
                  style: TextStyle(color: AppColors.textSecondary, fontSize: 13),
                ),
              ],
            ),
          ),
        );

      case _PreviewState.ready:
        if (_controller == null || !_controller!.value.isInitialized) {
          return const Center(child: CircularProgressIndicator(color: AppColors.accent));
        }
        return GestureDetector(
          onTap: () {
            setState(() {
              _controller!.value.isPlaying ? _controller!.pause() : _controller!.play();
            });
          },
          child: Stack(
            alignment: Alignment.center,
            children: [
              AspectRatio(
                aspectRatio: _controller!.value.aspectRatio,
                child: VideoPlayer(_controller!),
              ),
              if (!_controller!.value.isPlaying)
                const Icon(Icons.play_circle_fill, size: 48, color: Colors.white70),
            ],
          ),
        );

      case _PreviewState.error:
        return Center(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.error_outline, size: 32, color: AppColors.danger),
                const SizedBox(height: 8),
                const Text(
                  "Erreur pendant la génération ou la lecture",
                  style: TextStyle(color: AppColors.textSecondary, fontSize: 12),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 12),
                OutlinedButton(onPressed: _checkStatus, child: const Text('Réessayer')),
              ],
            ),
          ),
        );
    }
  }
}
