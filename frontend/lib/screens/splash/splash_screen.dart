
import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

import '../dashboard/dashboard_screen.dart';
import '../../core/theme/app_theme.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> {
  VideoPlayerController? _controller;
  bool _videoReady = false;
  bool _hasNavigated = false;

  @override
  void initState() {
    super.initState();
    _initializeVideo();
  }

  Future<void> _initializeVideo() async {
    try {
      final controller = VideoPlayerController.asset(
        'assets/images/vinyasa_intro.mp4',
      );

      _controller = controller;

      await controller.initialize();

      if (!mounted) return;

      await controller.setLooping(false);
      await controller.setVolume(0);
      await controller.play();

      setState(() {
        _videoReady = true;
      });

      controller.addListener(_videoListener);
    } catch (error) {
      debugPrint('VINYASA splash video error: $error');
      _openDashboard();
    }
  }

  void _videoListener() {
    final controller = _controller;

    if (controller == null || _hasNavigated) return;

    if (controller.value.isInitialized &&
        controller.value.position >= controller.value.duration &&
        !controller.value.isPlaying) {
      _openDashboard();
    }
  }

  void _openDashboard() {
    if (!mounted || _hasNavigated) return;

    _hasNavigated = true;

    Navigator.of(context).pushReplacement(
      MaterialPageRoute(
        builder: (_) => const DashboardScreen(),
      ),
    );
  }

  @override
  void dispose() {
    _controller?.removeListener(_videoListener);
    _controller?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;

    return Scaffold(
      backgroundColor: const Color(0xFF05080D),
      body: SizedBox.expand(
        child: Stack(
          fit: StackFit.expand,
          children: [
            if (_videoReady && controller != null)
              FittedBox(
                fit: BoxFit.cover,
                child: SizedBox(
                  width: controller.value.size.width,
                  height: controller.value.size.height,
                  child: VideoPlayer(controller),
                ),
              )
            else
              const ColoredBox(
                color: Color(0xFF05080D),
                child: Center(
                  child: CircularProgressIndicator(
                    color: AppTheme.primaryColor,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}