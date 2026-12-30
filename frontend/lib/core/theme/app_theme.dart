import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

enum VinyasaAppearanceMode { dark, light, system }

class AppearanceController extends ChangeNotifier {
  AppearanceController({FlutterSecureStorage? storage})
    : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'vinyasa.appearance';
  final FlutterSecureStorage _storage;
  VinyasaAppearanceMode _mode = VinyasaAppearanceMode.system;
  bool _loaded = false;

  VinyasaAppearanceMode get mode => _mode;
  bool get loaded => _loaded;

  ThemeMode get themeMode => switch (_mode) {
    VinyasaAppearanceMode.dark => ThemeMode.dark,
    VinyasaAppearanceMode.light => ThemeMode.light,
    VinyasaAppearanceMode.system => ThemeMode.system,
  };

  Future<void> load() async {
    final stored = await _storage.read(key: _key);
    _mode = switch (stored) {
      'dark' => VinyasaAppearanceMode.dark,
      'light' => VinyasaAppearanceMode.light,
      _ => VinyasaAppearanceMode.system,
    };
    _loaded = true;
    notifyListeners();
  }

  Future<void> setMode(VinyasaAppearanceMode mode) async {
    _mode = mode;
    notifyListeners();
    await _storage.write(
      key: _key,
      value: switch (mode) {
        VinyasaAppearanceMode.dark => 'dark',
        VinyasaAppearanceMode.light => 'light',
        VinyasaAppearanceMode.system => 'system',
      },
    );
  }
}

class AppearanceScope extends InheritedNotifier<AppearanceController> {
  const AppearanceScope({
    super.key,
    required AppearanceController controller,
    required super.child,
  }) : super(notifier: controller);

  static AppearanceController of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<AppearanceScope>();
    assert(scope != null, 'AppearanceScope must be provided above this widget');
    return scope!.notifier!;
  }
}

class VinyasaColors {
  VinyasaColors._();

  static const obsidian = Color(0xFF0F1318);
  static const blackTitanium = Color(0xFF191F26);
  static const smokedGlass = Color(0xFF303A44);
  static const brushedSteel = Color(0xFF67899F);
  static const liquidSilver = Color(0xFFA3AFBA);
  static const platinum = Color(0xFFE3E7EB);
  static const porcelain = Color(0xFFF5F5F3);
  static const titaniumBlue = Color(0xFF67899F);
  static const glacialSteel = Color(0xFFA3AFBA);

  static const darkSecondaryText = Color(0xFFC5CBD0);
  static const darkDisabled = Color(0xFF7B858B);
  static const lightText = Color(0xFF20262A);
  static const lightSecondaryText = Color(0xFF596269);
  static const lightDisabled = Color(0xFF8A9296);
  static const success = Color(0xFF78A68B);
  static const warning = Color(0xFFC7A56A);
  static const error = Color(0xFFD57A78);
  static const info = glacialSteel;
}

@immutable
class VinyasaPalette extends ThemeExtension<VinyasaPalette> {
  const VinyasaPalette({
    required this.background,
    required this.surface,
    required this.elevatedSurface,
    required this.foreground,
    required this.secondaryText,
    required this.technicalHighlight,
    required this.outline,
    required this.success,
    required this.warning,
    required this.error,
  });

  final Color background;
  final Color surface;
  final Color elevatedSurface;
  final Color foreground;
  final Color secondaryText;
  final Color technicalHighlight;
  final Color outline;
  final Color success;
  final Color warning;
  final Color error;

  static const dark = VinyasaPalette(
    background: VinyasaColors.obsidian,
    surface: VinyasaColors.blackTitanium,
    elevatedSurface: VinyasaColors.smokedGlass,
    foreground: VinyasaColors.platinum,
    secondaryText: VinyasaColors.darkSecondaryText,
    technicalHighlight: VinyasaColors.glacialSteel,
    outline: VinyasaColors.brushedSteel,
    success: VinyasaColors.success,
    warning: VinyasaColors.warning,
    error: VinyasaColors.error,
  );

  static const light = VinyasaPalette(
    background: VinyasaColors.porcelain,
    surface: Color(0xFFFFFFFF),
    elevatedSurface: Color(0xFFFFFFFF),
    foreground: VinyasaColors.lightText,
    secondaryText: VinyasaColors.lightSecondaryText,
    technicalHighlight: VinyasaColors.glacialSteel,
    outline: VinyasaColors.brushedSteel,
    success: Color(0xFF426B53),
    warning: Color(0xFF765A2D),
    error: Color(0xFF9C4C4A),
  );

  @override
  VinyasaPalette copyWith({
    Color? background,
    Color? surface,
    Color? elevatedSurface,
    Color? foreground,
    Color? secondaryText,
    Color? technicalHighlight,
    Color? outline,
    Color? success,
    Color? warning,
    Color? error,
  }) {
    return VinyasaPalette(
      background: background ?? this.background,
      surface: surface ?? this.surface,
      elevatedSurface: elevatedSurface ?? this.elevatedSurface,
      foreground: foreground ?? this.foreground,
      secondaryText: secondaryText ?? this.secondaryText,
      technicalHighlight: technicalHighlight ?? this.technicalHighlight,
      outline: outline ?? this.outline,
      success: success ?? this.success,
      warning: warning ?? this.warning,
      error: error ?? this.error,
    );
  }

  @override
  VinyasaPalette lerp(ThemeExtension<VinyasaPalette>? other, double t) {
    if (other is! VinyasaPalette) return this;
    return VinyasaPalette(
      background: Color.lerp(background, other.background, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      elevatedSurface: Color.lerp(elevatedSurface, other.elevatedSurface, t)!,
      foreground: Color.lerp(foreground, other.foreground, t)!,
      secondaryText: Color.lerp(secondaryText, other.secondaryText, t)!,
      technicalHighlight: Color.lerp(
        technicalHighlight,
        other.technicalHighlight,
        t,
      )!,
      outline: Color.lerp(outline, other.outline, t)!,
      success: Color.lerp(success, other.success, t)!,
      warning: Color.lerp(warning, other.warning, t)!,
      error: Color.lerp(error, other.error, t)!,
    );
  }
}

extension VinyasaPaletteContext on BuildContext {
  VinyasaPalette get vinyasaPalette {
    final theme = Theme.of(this);
    return theme.extension<VinyasaPalette>() ??
        (theme.brightness == Brightness.dark
            ? VinyasaPalette.dark
            : VinyasaPalette.light);
  }
}

class VinyasaSpacing {
  VinyasaSpacing._();
  static const double xs = 4;
  static const double sm = 8;
  static const double md = 12;
  static const double lg = 16;
  static const double xl = 20;
  static const double xxl = 24;
  static const double xxxl = 32;
}

class VinyasaRadii {
  VinyasaRadii._();
  static const double sm = 6;
  static const double md = 10;
  static const double lg = 14;
}

class VinyasaMotion {
  VinyasaMotion._();
  static const Duration micro = Duration(milliseconds: 150);
  static const Duration standard = Duration(milliseconds: 250);
  static const Duration large = Duration(milliseconds: 400);
  static const Curve curve = Curves.easeOutCubic;
}

class AppTheme {
  static const backgroundColor = VinyasaColors.obsidian;
  static const surfaceColor = VinyasaColors.blackTitanium;
  static const primaryColor = VinyasaColors.titaniumBlue;
  static const secondaryColor = VinyasaColors.darkSecondaryText;
  static const textColor = VinyasaColors.platinum;
  static const errorColor = VinyasaColors.error;

  static TextTheme _textTheme(Brightness brightness) {
    final color = brightness == Brightness.dark
        ? VinyasaColors.platinum
        : VinyasaColors.lightText;
    final secondary = brightness == Brightness.dark
        ? VinyasaColors.darkSecondaryText
        : VinyasaColors.lightSecondaryText;
    return TextTheme(
      displaySmall: TextStyle(
        fontFamily: 'Georgia',
        fontFamilyFallback: const ['serif', 'sans-serif'],
        color: color,
        fontWeight: FontWeight.w700,
      ),
      headlineMedium: TextStyle(
        fontFamily: 'Georgia',
        fontFamilyFallback: const ['serif', 'sans-serif'],
        color: color,
        fontWeight: FontWeight.w700,
      ),
      titleLarge: TextStyle(
        fontFamily: 'Manrope',
        fontFamilyFallback: const ['sans-serif'],
        color: color,
        fontWeight: FontWeight.w700,
      ),
      titleMedium: TextStyle(
        fontFamily: 'Inter',
        fontFamilyFallback: const ['sans-serif'],
        color: color,
        fontWeight: FontWeight.w600,
      ),
      bodyLarge: TextStyle(
        fontFamily: 'Inter',
        fontFamilyFallback: const ['sans-serif'],
        color: color,
      ),
      bodyMedium: TextStyle(
        fontFamily: 'Inter',
        fontFamilyFallback: const ['sans-serif'],
        color: secondary,
      ),
      labelLarge: TextStyle(
        fontFamily: 'Inter',
        fontFamilyFallback: const ['sans-serif'],
        color: color,
        fontWeight: FontWeight.w700,
      ),
      labelSmall: TextStyle(
        fontFamily: 'IBM Plex Mono',
        fontFamilyFallback: const ['monospace'],
        color: secondary,
        fontFeatures: const [FontFeature.tabularFigures()],
      ),
    );
  }

  static ThemeData get darkTheme {
    final scheme = const ColorScheme.dark(
      primary: VinyasaColors.titaniumBlue,
      onPrimary: Colors.white,
      secondary: VinyasaColors.glacialSteel,
      onSecondary: VinyasaColors.obsidian,
      surface: VinyasaColors.blackTitanium,
      onSurface: VinyasaColors.platinum,
      error: VinyasaColors.error,
      onError: VinyasaColors.obsidian,
      outline: VinyasaColors.brushedSteel,
    );
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      fontFamily: 'Inter',
      scaffoldBackgroundColor: VinyasaColors.obsidian,
      canvasColor: VinyasaColors.obsidian,
      colorScheme: scheme,
      textTheme: _textTheme(Brightness.dark),
      extensions: const [VinyasaPalette.dark],
      appBarTheme: const AppBarTheme(
        backgroundColor: VinyasaColors.obsidian,
        foregroundColor: VinyasaColors.platinum,
        elevation: 0,
        centerTitle: false,
        scrolledUnderElevation: 0,
        surfaceTintColor: Colors.transparent,
      ),
      cardTheme: CardThemeData(
        color: VinyasaColors.blackTitanium,
        elevation: 2,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.md),
          side: const BorderSide(color: VinyasaColors.smokedGlass),
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: VinyasaColors.titaniumBlue,
          foregroundColor: Colors.white,
          minimumSize: const Size(64, 50),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          ),
          animationDuration: VinyasaMotion.micro,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: VinyasaColors.glacialSteel,
          side: const BorderSide(color: VinyasaColors.brushedSteel),
          minimumSize: const Size(64, 50),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          ),
          animationDuration: VinyasaMotion.micro,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: VinyasaColors.glacialSteel,
          animationDuration: VinyasaMotion.micro,
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: VinyasaColors.blackTitanium,
        hintStyle: const TextStyle(color: VinyasaColors.darkDisabled),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(color: VinyasaColors.brushedSteel),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(color: VinyasaColors.brushedSteel),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(
            color: VinyasaColors.titaniumBlue,
            width: 1.5,
          ),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(color: VinyasaColors.error),
        ),
      ),
      progressIndicatorTheme: const ProgressIndicatorThemeData(
        color: VinyasaColors.titaniumBlue,
        linearTrackColor: VinyasaColors.smokedGlass,
      ),
      dividerTheme: const DividerThemeData(
        color: VinyasaColors.smokedGlass,
        thickness: 1,
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: VinyasaColors.smokedGlass,
        contentTextStyle: const TextStyle(color: VinyasaColors.platinum),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
        ),
        behavior: SnackBarBehavior.floating,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: VinyasaColors.blackTitanium,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.md),
        ),
      ),
    );
  }

  static ThemeData get lightTheme {
    final scheme = const ColorScheme.light(
      primary: VinyasaColors.titaniumBlue,
      onPrimary: Colors.white,
      secondary: VinyasaColors.glacialSteel,
      onSecondary: VinyasaColors.obsidian,
      surface: VinyasaColors.porcelain,
      onSurface: VinyasaColors.lightText,
      error: Color(0xFF9C4C4A),
      onError: VinyasaColors.porcelain,
      outline: VinyasaColors.brushedSteel,
    );
    final base = ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      fontFamily: 'Inter',
      colorScheme: scheme,
      scaffoldBackgroundColor: VinyasaColors.porcelain,
      canvasColor: VinyasaColors.porcelain,
      textTheme: _textTheme(Brightness.light),
      extensions: const [VinyasaPalette.light],
    );
    return base.copyWith(
      appBarTheme: const AppBarTheme(
        backgroundColor: VinyasaColors.porcelain,
        foregroundColor: VinyasaColors.lightText,
        elevation: 0,
      ),
      cardTheme: CardThemeData(
        color: const Color(0xFFFFFFFF),
        elevation: 1,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.lg),
          side: const BorderSide(color: Color(0xFFD9DDDF)),
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: VinyasaColors.titaniumBlue,
          foregroundColor: Colors.white,
          minimumSize: const Size(64, 50),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: VinyasaColors.lightText,
          side: const BorderSide(color: VinyasaColors.brushedSteel),
          minimumSize: const Size(64, 50),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: const Color(0xFFFFFFFF),
        hintStyle: const TextStyle(color: VinyasaColors.lightDisabled),
        labelStyle: const TextStyle(color: VinyasaColors.lightSecondaryText),
        prefixIconColor: VinyasaColors.lightSecondaryText,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(color: VinyasaColors.brushedSteel),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(color: VinyasaColors.brushedSteel),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(
            color: VinyasaColors.titaniumBlue,
            width: 1.5,
          ),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
          borderSide: const BorderSide(color: Color(0xFF9C4C4A)),
        ),
      ),
      dividerTheme: const DividerThemeData(
        color: Color(0xFFD9DDDF),
        thickness: 1,
      ),
      progressIndicatorTheme: const ProgressIndicatorThemeData(
        color: VinyasaColors.titaniumBlue,
        linearTrackColor: Color(0xFFD9DDDF),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: VinyasaColors.blackTitanium,
        contentTextStyle: const TextStyle(color: VinyasaColors.porcelain),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.sm),
        ),
        behavior: SnackBarBehavior.floating,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: const Color(0xFFFFFFFF),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(VinyasaRadii.md),
        ),
      ),
    );
  }
}
