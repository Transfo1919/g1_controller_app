import 'dart:async';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../theme/app_theme.dart';

/// Lecteur MJPEG minimal : lit le flux HTTP multipart/x-mixed-replace
/// brique par brique et repère les trames JPEG directement par leurs
/// marqueurs (SOI 0xFFD8 / EOI 0xFFD9), plutôt que de parser précisément
/// les séparateurs multipart — plus robuste aux variations de format, et
/// évite d'ajouter un package externe pour un composant aussi central.
class MjpegView extends StatefulWidget {
  final String url;
  final BoxFit fit;
  const MjpegView({super.key, required this.url, this.fit = BoxFit.cover});

  @override
  State<MjpegView> createState() => _MjpegViewState();
}

class _MjpegViewState extends State<MjpegView> {
  Uint8List? _frame;
  bool _error = false;
  StreamSubscription<List<int>>? _sub;
  http.Client? _client;
  final List<int> _buffer = [];

  @override
  void initState() {
    super.initState();
    _connect();
  }

  @override
  void didUpdateWidget(covariant MjpegView old) {
    super.didUpdateWidget(old);
    if (old.url != widget.url) {
      _disconnect();
      _frame = null;
      _error = false;
      _connect();
    }
  }

  Future<void> _connect() async {
    try {
      _client = http.Client();
      final req = http.Request('GET', Uri.parse(widget.url));
      final res = await _client!.send(req);
      if (res.statusCode != 200) {
        if (mounted) setState(() => _error = true);
        return;
      }
      _sub = res.stream.listen(
        _onData,
        onError: (_) {
          if (mounted) setState(() => _error = true);
        },
        onDone: () {
          if (mounted) setState(() => _error = true);
        },
        cancelOnError: true,
      );
    } catch (_) {
      if (mounted) setState(() => _error = true);
    }
  }

  void _onData(List<int> chunk) {
    _buffer.addAll(chunk);
    // Sécurité anti-fuite mémoire : si le buffer grossit sans jamais
    // trouver de trame complète (flux corrompu), on le vide.
    if (_buffer.length > 5 * 1024 * 1024) {
      _buffer.clear();
      return;
    }
    while (true) {
      final start = _indexOfMarker(_buffer, 0, 0xFF, 0xD8);
      if (start == -1) {
        _buffer.clear();
        break;
      }
      final end = _indexOfMarker(_buffer, start + 2, 0xFF, 0xD9);
      if (end == -1) {
        if (start > 0) _buffer.removeRange(0, start); // garde le SOI en tête, attend la suite
        break;
      }
      final frameBytes = Uint8List.fromList(_buffer.sublist(start, end + 2));
      _buffer.removeRange(0, end + 2);
      if (mounted) setState(() => _frame = frameBytes);
    }
  }

  int _indexOfMarker(List<int> bytes, int from, int a, int b) {
    for (int i = from; i < bytes.length - 1; i++) {
      if (bytes[i] == a && bytes[i + 1] == b) return i;
    }
    return -1;
  }

  void _disconnect() {
    _sub?.cancel();
    _sub = null;
    _client?.close();
    _client = null;
    _buffer.clear();
  }

  @override
  void dispose() {
    _disconnect();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_error) {
      return const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.videocam_off_outlined, color: AppColors.textDim, size: 28),
            SizedBox(height: 6),
            Text('Flux caméra indisponible', style: TextStyle(color: AppColors.textDim, fontSize: 11)),
          ],
        ),
      );
    }
    if (_frame == null) {
      return const Center(
        child: SizedBox(
          width: 24, height: 24,
          child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.textDim),
        ),
      );
    }
    return Image.memory(_frame!, fit: widget.fit, gaplessPlayback: true);
  }
}
