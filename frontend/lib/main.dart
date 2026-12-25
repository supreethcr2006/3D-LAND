import 'package:flutter/material.dart';

import 'core/theme/app_theme.dart';
import 'core/constants/app_constants.dart';
import 'core/network/auth_session_service.dart';
import 'core/network/auth_startup_controller.dart';
import 'screens/splash/splash_screen.dart';

void main() {
  runApp(const LandGenApp());
}

class LandGenApp extends StatefulWidget {
  const LandGenApp({super.key, this.authController});

  final AuthStartupController? authController;

  @override
  State<LandGenApp> createState() => _LandGenAppState();
}

class _LandGenAppState extends State<LandGenApp> {
  late AuthStartupController _startupController;
  late AppearanceController _appearanceController;
  bool _ownsStartupController = false;

  @override
  void initState() {
    super.initState();
    _replaceStartupController(widget.authController);
    _appearanceController = AppearanceController();
    _appearanceController.load();
  }

  @override
  void didUpdateWidget(covariant LandGenApp oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.authController != widget.authController) {
      _replaceStartupController(widget.authController);
    }
  }

  void _replaceStartupController(AuthStartupController? suppliedController) {
    if (_ownsStartupController) _startupController.dispose();
    _ownsStartupController = suppliedController == null;
    _startupController =
        suppliedController ??
        AuthStartupController(AuthSessionService.instance);
  }

  @override
  void dispose() {
    _appearanceController.dispose();
    if (_ownsStartupController) _startupController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _appearanceController,
      builder: (context, _) => AppearanceScope(
        controller: _appearanceController,
        child: MaterialApp(
          title: AppConstants.appName,
          debugShowCheckedModeBanner: false,
          theme: AppTheme.lightTheme,
          darkTheme: AppTheme.darkTheme,
          themeMode: _appearanceController.themeMode,
          home: SplashScreen(authController: _startupController),
        ),
      ),
    );
  }
}
