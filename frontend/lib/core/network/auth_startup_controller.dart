import 'dart:async';

import 'package:flutter/foundation.dart';

import 'auth_session_service.dart';

enum AuthStartupStatus { idle, initializing, ready, unavailable, retrying }

class AuthStartupController extends ChangeNotifier {
  AuthStartupController(
    this._service, {
    this.timeout = const Duration(seconds: 8),
  });

  final AuthSessionService _service;
  final Duration timeout;
  AuthStartupStatus status = AuthStartupStatus.idle;
  String? message;
  Future<AuthSession?>? _startupFuture;

  bool get isReady => status == AuthStartupStatus.ready;

  Future<AuthSession?> start() {
    if (_startupFuture != null) return _startupFuture!;
    status = AuthStartupStatus.initializing;
    message = null;
    notifyListeners();
    _startupFuture = _initialize();
    return _startupFuture!;
  }

  Future<void> retry() async {
    status = AuthStartupStatus.retrying;
    message = null;
    _startupFuture = null;
    notifyListeners();
    await start();
  }

  Future<AuthSession?> _initialize() async {
    try {
      final session = await _restoreOrCreateSession().timeout(timeout);
      status = session == null
          ? AuthStartupStatus.unavailable
          : AuthStartupStatus.ready;
      message = session == null
          ? 'Local guest session unavailable. Retry is available.'
          : null;
      notifyListeners();
      return session;
    } on TimeoutException {
      status = AuthStartupStatus.unavailable;
      message = 'Secure guest authentication timed out. Retry is available.';
      notifyListeners();
      return null;
    } on LandAuthException {
      status = AuthStartupStatus.unavailable;
      message = 'Local guest session is unavailable. Retry is available.';
      notifyListeners();
      return null;
    } catch (_) {
      status = AuthStartupStatus.unavailable;
      message =
          'Secure guest authentication is unavailable. Retry is available.';
      notifyListeners();
      return null;
    }
  }

  Future<AuthSession?> _restoreOrCreateSession() async {
    final restored = await _service.restoreSession();
    if (restored != null) return restored;
    if (!_service.isConfigured) return null;
    return _service.ensureGuestSession();
  }
}
