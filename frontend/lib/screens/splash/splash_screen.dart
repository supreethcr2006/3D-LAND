import 'dart:async';

import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

import '../shell/app_shell.dart';
import '../../core/theme/app_theme.dart';
import '../../core/network/auth_startup_controller.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({
    super.key,
    this.authController,
    this.videoInitializer,
    this.dashboardBuilder,
  });

  final AuthStartupController? authController;
  final Future<VideoPlayerController> Function(String asset)? videoInitializer;
  final WidgetBuilder? dashboardBuilder;

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen>
    with WidgetsBindingObserver {
  VideoPlayerController? _controller;
  bool _videoReady = false;
  bool _hasNavigated = false;
  bool _showFallback = false;
  bool _videoInitializationStarted = false;
  Timer? _splashTimeout;
  DateTime? _navigationDeadline;
  Duration? _navigationRemaining;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.authController?.start();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_videoInitializationStarted) return;
    _videoInitializationStarted = true;
    if (MediaQuery.of(context).disableAnimations) {
      _showFallback = true;
      _scheduleNavigation(const Duration(milliseconds: 350));
    } else {
      _initializeVideo();
    }
  }

  Future<void> _initializeVideo() async {
    try {
      final controller =
          widget.videoInitializer?.call('assets/images/vinyasa_intro.mp4') ??
          Future.value(
            VideoPlayerController.asset('assets/images/vinyasa_intro.mp4'),
          );
      final initializedController = await controller.timeout(
        const Duration(seconds: 5),
      );
      _controller = initializedController;
      await initializedController.initialize().timeout(
        const Duration(seconds: 5),
      );
      if (!mounted) {
        await initializedController.dispose();
        return;
      }
      await initializedController.setLooping(false);
      await initializedController.setVolume(0);
      if (WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed ||
          WidgetsBinding.instance.lifecycleState == null) {
        await initializedController.play();
      }
      if (!mounted) return;
      setState(() => _videoReady = true);
      initializedController.addListener(_videoListener);
      _scheduleNavigation(const Duration(seconds: 6));
    } catch (error) {
      if (!mounted) return;
      debugPrint('VINYASA splash video error: $error');
      setState(() => _showFallback = true);
      _scheduleNavigation(const Duration(milliseconds: 350));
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

  bool get _isAppResumed {
    final state = WidgetsBinding.instance.lifecycleState;
    return state == null || state == AppLifecycleState.resumed;
  }

  void _scheduleNavigation(Duration delay) {
    _splashTimeout?.cancel();
    _navigationRemaining = delay;
    _navigationDeadline = null;
    if (_isAppResumed) _resumeNavigationTimer();
  }

  void _resumeNavigationTimer() {
    if (_hasNavigated || _navigationRemaining == null) return;
    final delay = _navigationRemaining!;
    _splashTimeout?.cancel();
    _navigationRemaining = null;
    _navigationDeadline = DateTime.now().add(delay);
    _splashTimeout = Timer(delay, () {
      _navigationRemaining = null;
      _navigationDeadline = null;
      _splashTimeout = null;
      _openDashboard();
    });
  }

  void _pauseNavigationTimer() {
    final deadline = _navigationDeadline;
    if (deadline == null) return;
    final remaining = deadline.difference(DateTime.now());
    _navigationRemaining = remaining.isNegative ? Duration.zero : remaining;
    _splashTimeout?.cancel();
    _splashTimeout = null;
    _navigationDeadline = null;
  }

  void _openDashboard() {
    if (!mounted || _hasNavigated) return;
    if (!_isAppResumed) {
      _navigationRemaining = Duration.zero;
      return;
    }
    _hasNavigated = true;
    _splashTimeout?.cancel();
    _navigationRemaining = null;
    _navigationDeadline = null;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(
        builder:
            widget.dashboardBuilder ??
            (_) => AppShell(authController: widget.authController),
      ),
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final controller = _controller;
    if (state == AppLifecycleState.resumed) {
      if (_navigationRemaining != null) _resumeNavigationTimer();
      if (!_hasNavigated) {
        if (controller != null && controller.value.isInitialized) {
          controller.play();
        }
      }
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.inactive ||
        state == AppLifecycleState.hidden) {
      _pauseNavigationTimer();
      if (controller != null && controller.value.isInitialized) {
        controller.pause();
      }
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _splashTimeout?.cancel();
    _controller?.removeListener(_videoListener);
    _controller?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    return Scaffold(
      backgroundColor: VinyasaColors.obsidian,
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
            else if (_showFallback)
              Image.asset(
                'assets/images/vinyasa_splash.webp',
                fit: BoxFit.cover,
                errorBuilder: (_, _, _) =>
                    const ColoredBox(color: VinyasaColors.obsidian),
              )
            else
              ColoredBox(
                color: VinyasaColors.obsidian,
                child: Center(
                  child: Image.asset(
                    'assets/images/vinyasa_splash.webp',
                    fit: BoxFit.contain,
                    errorBuilder: (_, _, _) => const SizedBox.shrink(),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
