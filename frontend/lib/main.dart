
import 'package:flutter/material.dart';

import 'core/theme/app_theme.dart';
import 'screens/splash/splash_screen.dart';

void main() {
  runApp(const LandGenApp());
}

class LandGenApp extends StatelessWidget {
  const LandGenApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'LandGen 3D',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.darkTheme,
      home: const SplashScreen(),
    );
  }
}
