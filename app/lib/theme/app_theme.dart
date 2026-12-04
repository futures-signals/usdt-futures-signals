import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class AppColors {
  static const background = Color(0xFF0B1120);
  static const surface = Color(0xFF131A2B);
  static const surface2 = Color(0xFF1B2333);
  static const border = Color(0xFF26303F);
  static const long = Color(0xFF16C784);
  static const short = Color(0xFFF6465D);
  static const buttonYellow = Color(0xFFF0B90B);
  static const buttonText = Color(0xFF0B1120);
  static const info = Color(0xFF3B82F6);
  static const textPrimary = Color(0xFFE8ECF4);
  static const textMuted = Color(0xFF8B93A7);
  static const warning = Color(0xFFF0B90B);
  static const danger = Color(0xFFF6465D);
}

class AppTheme {
  static ThemeData get darkTheme {
    final base = ThemeData.dark(useMaterial3: true);
    return base.copyWith(
      scaffoldBackgroundColor: AppColors.background,
      colorScheme: const ColorScheme.dark(
        primary: AppColors.buttonYellow,
        surface: AppColors.surface,
        background: AppColors.background,
        onPrimary: AppColors.buttonText,
        onSurface: AppColors.textPrimary,
        error: AppColors.danger,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.background,
        elevation: 0,
        centerTitle: true,
        titleTextStyle: TextStyle(
          color: AppColors.textPrimary,
          fontSize: 18,
          fontWeight: FontWeight.w700,
        ),
        iconTheme: IconThemeData(color: AppColors.textPrimary),
      ),
      cardTheme: CardThemeData(
        color: AppColors.surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border, width: 1),
        ),
        margin: EdgeInsets.zero,
      ),
      chipTheme: ChipThemeData(
        backgroundColor: AppColors.surface2,
        side: const BorderSide(color: AppColors.border),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
        labelStyle: const TextStyle(color: AppColors.textPrimary, fontSize: 12),
      ),
      textTheme: GoogleFonts.cairoTextTheme(base.textTheme).copyWith(
        // كل النصوص بالعربي Cairo، والأرقام tabular عشان متتهزش
        bodyLarge: GoogleFonts.cairo(fontSize: 16, color: AppColors.textPrimary),
        bodyMedium: GoogleFonts.cairo(fontSize: 14, color: AppColors.textPrimary),
        bodySmall: GoogleFonts.cairo(fontSize: 12, color: AppColors.textMuted),
        titleLarge: GoogleFonts.cairo(fontSize: 20, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
        titleMedium: GoogleFonts.cairo(fontSize: 16, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
        labelLarge: GoogleFonts.cairo(fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.buttonText),
      ),
      dividerTheme: const DividerThemeData(color: AppColors.border, thickness: 1),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.buttonYellow,
          foregroundColor: AppColors.buttonText,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 24),
          textStyle: GoogleFonts.cairo(fontSize: 14, fontWeight: FontWeight.w700),
        ),
      ),
      tabBarTheme: const TabBarThemeData(
        labelColor: AppColors.textPrimary,
        unselectedLabelColor: AppColors.textMuted,
        indicatorColor: AppColors.buttonYellow,
        indicatorSize: TabBarIndicatorSize.tab,
      ),
    );
  }
}
