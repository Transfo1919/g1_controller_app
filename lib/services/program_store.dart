import 'package:shared_preferences/shared_preferences.dart';
import '../models/program.dart';

/// Persistance locale des programmes — stockés sur l'appareil (tablette/
/// téléphone), pas sur le robot. Un programme n'est qu'une séquence de
/// commandes déjà supportées par l'API ; rien à écrire côté robot.
class ProgramStore {
  static const _key = 'g1_programs_v1';

  Future<List<Program>> loadAll() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_key);
    if (raw == null || raw.isEmpty) return [];
    try {
      return Program.decodeList(raw);
    } catch (_) {
      return [];
    }
  }

  Future<void> saveAll(List<Program> programs) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, Program.encodeList(programs));
  }

  Future<void> upsert(Program program) async {
    final all = await loadAll();
    final idx = all.indexWhere((p) => p.id == program.id);
    if (idx >= 0) {
      all[idx] = program;
    } else {
      all.add(program);
    }
    await saveAll(all);
  }

  Future<void> delete(String id) async {
    final all = await loadAll();
    all.removeWhere((p) => p.id == id);
    await saveAll(all);
  }
}
