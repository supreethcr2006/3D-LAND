
import 'package:flutter/material.dart';

class AppTheme {
  static const Color backgroundColor = Color(0xFF101827);
  static const Color surfaceColor = Color(0xFF172536);
  static const Color primaryColor = Color(0xFF20B486);
  static const Color secondaryColor = Color(0xFF8291A5);
  static const Color textColor = Color(0xFFF5F7FA);
  static const Color errorColor = Color(0xFFEF5350);

  static ThemeData get darkTheme {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      scaffoldBackgroundColor: backgroundColor,
      colorScheme: const ColorScheme.dark(
        primary: primaryColor,
        secondary: secondaryColor,
        surface: surfaceColor,
        error: errorColor,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: backgroundColor,
        foregroundColor: textColor,
        elevation: 0,
      ),
      cardTheme: CardThemeData(
        color: surfaceColor,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
        ),
      ),
    );
  }
}
