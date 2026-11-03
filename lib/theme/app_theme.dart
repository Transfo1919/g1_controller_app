import 'package:flutter/material.dart';

/// Design tokens de l'app G1 Controller.
/// Direction : panneau de contrôle robotique — sombre, technique, données en
/// mono, un seul accent réservé aux états actifs/critiques.
class AppColors {
  static const bg = Color(0xFF0B0D0F);
  static const surface = Color(0xFF14171A);
  static const surfaceElevated = Color(0xFF1C2024);
  static const border = Color(0xFF262B30);

  static const textPrimary = Color(0xFFE8EAED);
  static const textSecondary = Color(0xFF8B92A0);
  static const textDim = Color(0xFF565C66);

  static const accent = Color(0xFFFFB020); // ambre signal
  static const ok = Color(0xFF3ED598); // connecté / nominal
  static const danger = Color(0xFFFF4B4B); // urgence
  static const info = Color(0xFF4FD1FF); // data highlight
}

/// Label de section façon "TELEMETRY" / "STATUS" — utilisé partout pour
/// garder un vocabulaire technique cohérent entre les écrans.
class SectionEyebrow extends StatelessWidget {
  final String text;
  final Color color;
  const SectionEyebrow(this.text, {super.key, this.color = AppColors.textDim});

  @override
  Widget build(BuildContext context) {
    return Text(
      text.toUpperCase(),
      style: TextStyle(
        fontSize: 11,
        fontWeight: FontWeight.w600,
        letterSpacing: 2.2,
        color: color,
      ),
    );
  }
}

final ThemeData g1Theme = ThemeData(
  useMaterial3: true,
  scaffoldBackgroundColor: AppColors.bg,
  brightness: Brightness.dark,
  colorScheme: const ColorScheme.dark(
    surface: AppColors.surface,
    primary: AppColors.accent,
    error: AppColors.danger,
    onSurface: AppColors.textPrimary,
  ),
  fontFamily: 'Roboto',
  textTheme: const TextTheme(
    // Titres d'écran : serrés, un peu de personnalité
    headlineSmall: TextStyle(
      fontSize: 22,
      fontWeight: FontWeight.w700,
      letterSpacing: -0.4,
      color: AppColors.textPrimary,
    ),
    titleMedium: TextStyle(
      fontSize: 16,
      fontWeight: FontWeight.w600,
      color: AppColors.textPrimary,
    ),
    bodyMedium: TextStyle(
      fontSize: 14,
      color: AppColors.textSecondary,
      height: 1.4,
    ),
    labelSmall: TextStyle(
      fontSize: 11,
      letterSpacing: 1.5,
      color: AppColors.textDim,
    ),
  ),
  appBarTheme: const AppBarTheme(
    backgroundColor: AppColors.bg,
    elevation: 0,
    scrolledUnderElevation: 0,
    centerTitle: false,
    titleTextStyle: TextStyle(
      fontSize: 18,
      fontWeight: FontWeight.w700,
      letterSpacing: -0.2,
      color: AppColors.textPrimary,
    ),
  ),
  cardTheme: CardThemeData(
    color: AppColors.surface,
    elevation: 0,
    shape: RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(14),
      side: const BorderSide(color: AppColors.border),
    ),
  ),
  dividerTheme: const DividerThemeData(color: AppColors.border, thickness: 1),
  navigationBarTheme: NavigationBarThemeData(
    backgroundColor: AppColors.surface,
    indicatorColor: AppColors.accent.withValues(alpha: 0.16),
    labelTextStyle: WidgetStateProperty.resolveWith((states) {
      final selected = states.contains(WidgetState.selected);
      return TextStyle(
        fontSize: 11,
        fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
        color: selected ? AppColors.accent : AppColors.textSecondary,
      );
    }),
    iconTheme: WidgetStateProperty.resolveWith((states) {
      final selected = states.contains(WidgetState.selected);
      return IconThemeData(
        color: selected ? AppColors.accent : AppColors.textSecondary,
      );
    }),
  ),
  filledButtonTheme: FilledButtonThemeData(
    style: FilledButton.styleFrom(
      backgroundColor: AppColors.surfaceElevated,
      foregroundColor: AppColors.textPrimary,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      padding: const EdgeInsets.symmetric(vertical: 14),
      textStyle: const TextStyle(fontWeight: FontWeight.w600),
    ),
  ),
  outlinedButtonTheme: OutlinedButtonThemeData(
    style: OutlinedButton.styleFrom(
      foregroundColor: AppColors.textPrimary,
      side: const BorderSide(color: AppColors.border),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      padding: const EdgeInsets.symmetric(vertical: 14),
    ),
  ),
  inputDecorationTheme: InputDecorationTheme(
    filled: true,
    fillColor: AppColors.surface,
    border: OutlineInputBorder(
      borderRadius: BorderRadius.circular(12),
      borderSide: const BorderSide(color: AppColors.border),
    ),
    enabledBorder: OutlineInputBorder(
      borderRadius: BorderRadius.circular(12),
      borderSide: const BorderSide(color: AppColors.border),
    ),
    focusedBorder: OutlineInputBorder(
      borderRadius: BorderRadius.circular(12),
      borderSide: const BorderSide(color: AppColors.accent),
    ),
    labelStyle: const TextStyle(color: AppColors.textSecondary),
  ),
);
