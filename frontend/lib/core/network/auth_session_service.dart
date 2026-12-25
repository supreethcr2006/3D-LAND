import 'dart:async';
import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

abstract interface class AuthCredentialStore {
  Future<String?> read();
  Future<void> write(String value);
  Future<void> delete();
}

class SecureAuthCredentialStore implements AuthCredentialStore {
  SecureAuthCredentialStore([FlutterSecureStorage? storage])
    : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'landgen.auth.session';
  final FlutterSecureStorage _storage;

  @override
  Future<String?> read() => _storage.read(key: _key);

  @override
  Future<void> write(String value) => _storage.write(key: _key, value: value);

  @override
  Future<void> delete() => _storage.delete(key: _key);
}

class AuthSession {
  const AuthSession({
    required this.accessToken,
    required this.refreshToken,
    required this.expiresAt,
    required this.user,
  });

  final String accessToken;
  final String refreshToken;
  final DateTime expiresAt;
  final Map<String, dynamic> user;

  factory AuthSession.fromJson(Map<String, dynamic> json) {
    final accessToken = json['access_token'];
    final refreshToken = json['refresh_token'];
    final expiresIn = json['expires_in'];
    final userValue = json['user'];
    if (accessToken is! String ||
        accessToken.isEmpty ||
        refreshToken is! String ||
        refreshToken.isEmpty ||
        expiresIn is! num ||
        !expiresIn.isFinite ||
        userValue is! Map) {
      throw const FormatException('Supabase returned an incomplete session.');
    }
    return AuthSession(
      accessToken: accessToken,
      refreshToken: refreshToken,
      expiresAt: DateTime.now().add(Duration(seconds: expiresIn.toInt())),
      user: Map<String, dynamic>.from(userValue),
    );
  }

  Map<String, Object?> toJson() => {
    'access_token': accessToken,
    'refresh_token': refreshToken,
    'expires_at': expiresAt.toUtc().toIso8601String(),
    'user': user,
  };

  factory AuthSession.fromStoredJson(Map<String, dynamic> json) {
    final accessToken = json['access_token'];
    final refreshToken = json['refresh_token'];
    final expiresAt = json['expires_at'];
    final user = json['user'];
    if (accessToken is! String ||
        accessToken.isEmpty ||
        refreshToken is! String ||
        refreshToken.isEmpty ||
        expiresAt is! String ||
        user is! Map) {
      throw const FormatException('Stored authentication session is invalid.');
    }
    final parsedExpiry = DateTime.tryParse(expiresAt);
    if (parsedExpiry == null) {
      throw const FormatException('Stored authentication expiry is invalid.');
    }
    return AuthSession(
      accessToken: accessToken,
      refreshToken: refreshToken,
      expiresAt: parsedExpiry,
      user: Map<String, dynamic>.from(user),
    );
  }
}

class LandAuthException implements Exception {
  const LandAuthException(this.message);

  final String message;

  @override
  String toString() => message;
}

class AuthSessionService {
  AuthSessionService({
    http.Client? client,
    AuthCredentialStore? credentialStore,
    Uri? supabaseUri,
    String? publishableKey,
  }) : _client = client ?? http.Client(),
       _credentialStore = credentialStore ?? SecureAuthCredentialStore(),
       _supabaseUri = supabaseUri ?? configuredSupabaseUri,
       _publishableKey = publishableKey ?? configuredPublishableKey;

  static const configuredSupabaseUrl = String.fromEnvironment(
    'LAND_SUPABASE_URL',
  );
  static const configuredPublishableKey = String.fromEnvironment(
    'LAND_SUPABASE_PUBLISHABLE_KEY',
  );
  static final instance = AuthSessionService();

  final http.Client _client;
  final AuthCredentialStore _credentialStore;
  final Uri? _supabaseUri;
  final String _publishableKey;
  AuthSession? _session;
  bool _restored = false;
  Future<AuthSession?>? _restoreFuture;
  Future<AuthSession>? _guestSignInFuture;
  Future<AuthSession>? _refreshFuture;

  static Uri? get configuredSupabaseUri {
    if (configuredSupabaseUrl.isEmpty) return null;
    final uri = Uri.tryParse(configuredSupabaseUrl);
    if (uri == null ||
        !{'http', 'https'}.contains(uri.scheme) ||
        !uri.hasAuthority ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty) {
      throw StateError('LAND_SUPABASE_URL must be an absolute HTTP(S) URL.');
    }
    if (uri.scheme == 'http' &&
        !{'localhost', '127.0.0.1', '::1'}.contains(uri.host)) {
      throw StateError(
        'LAND_SUPABASE_URL must use HTTPS outside local development.',
      );
    }
    return uri;
  }

  AuthSession? get currentSession => _session;
  bool get isConfigured => _supabaseUri != null && _publishableKey.isNotEmpty;

  Future<AuthSession?> restoreSession() {
    if (_restored) return Future.value(_session);
    return _restoreFuture ??= _readStoredSession();
  }

  Future<AuthSession?> _readStoredSession() async {
    try {
      final encoded = await _credentialStore.read();
      if (encoded == null) {
        _restored = true;
        return null;
      }
      final decoded = jsonDecode(encoded);
      if (decoded is! Map) {
        throw const FormatException(
          'Stored authentication session is invalid.',
        );
      }
      _session = AuthSession.fromStoredJson(Map<String, dynamic>.from(decoded));
      _restored = true;
      if (_session!.expiresAt.isBefore(
        DateTime.now().add(const Duration(seconds: 45)),
      )) {
        return await refreshSession();
      }
      return _session;
    } on FormatException {
      await _credentialStore.delete();
      _session = null;
      _restored = true;
      return null;
    } catch (_) {
      _restoreFuture = null;
      rethrow;
    }
  }

  Future<AuthSession?> ensureGuestSession() async {
    if (!isConfigured) return null;
    final restored = await restoreSession();
    if (restored != null) return restored;
    final existingRequest = _guestSignInFuture;
    if (existingRequest != null) return existingRequest;
    final request = _signInAnonymously();
    _guestSignInFuture = request;
    try {
      return await request;
    } finally {
      if (identical(_guestSignInFuture, request)) {
        _guestSignInFuture = null;
      }
    }
  }

  Future<AuthSession> _signInAnonymously() async {
    final response = await _request(
      'POST',
      '/auth/v1/signup',
      body: const {'data': <String, Object?>{}},
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _error(response);
    }
    return _saveSession(_decodeObject(response.body));
  }

  Future<AuthSession?> signUp(String email, String password) async {
    final response = await _request(
      'POST',
      '/auth/v1/signup',
      body: {'email': email.trim(), 'password': password},
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _error(response);
    }
    final decoded = _decodeObject(response.body);
    if (decoded['access_token'] == null) {
      return null;
    }
    return _saveSession(decoded);
  }

  Future<AuthSession> signIn(String email, String password) async {
    final response = await _request(
      'POST',
      '/auth/v1/token',
      query: {'grant_type': 'password'},
      body: {'email': email.trim(), 'password': password},
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _error(response);
    }
    return _saveSession(_decodeObject(response.body));
  }

  Future<AuthSession> refreshSession() async {
    final existingRequest = _refreshFuture;
    if (existingRequest != null) return existingRequest;
    final request = _refreshStoredSession();
    _refreshFuture = request;
    try {
      return await request;
    } finally {
      if (identical(_refreshFuture, request)) {
        _refreshFuture = null;
      }
    }
  }

  Future<AuthSession> _refreshStoredSession() async {
    final session = _session;
    if (session == null) {
      throw const LandAuthException('Sign in before refreshing the session.');
    }
    final response = await _request(
      'POST',
      '/auth/v1/token',
      query: {'grant_type': 'refresh_token'},
      body: {'refresh_token': session.refreshToken},
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      if (_isRejectedRefreshToken(response)) {
        await _clearLocalSession();
      }
      throw _error(response);
    }
    final refreshed = _decodeObject(response.body);
    final refreshedUser = refreshed['user'];
    if (refreshedUser is! Map || refreshedUser['id'] != session.user['id']) {
      throw const LandAuthException(
        'Supabase returned a different user while refreshing the session.',
      );
    }
    return _saveSession(refreshed);
  }

  Future<String?> getAccessToken() async {
    final session = await ensureGuestSession();
    if (session == null) return null;
    if (session.expiresAt.isBefore(
      DateTime.now().add(const Duration(seconds: 45)),
    )) {
      return (await refreshSession()).accessToken;
    }
    return session.accessToken;
  }

  Future<void> signOut() async {
    final session = _session;
    LandAuthException? remoteError;
    if (session != null) {
      try {
        final response = await _request(
          'POST',
          '/auth/v1/logout',
          accessToken: session.accessToken,
        );
        if (response.statusCode < 200 || response.statusCode >= 300) {
          remoteError = _error(response);
        }
      } on LandAuthException catch (error) {
        remoteError = error;
      }
    }
    await _credentialStore.delete();
    _session = null;
    _restored = true;
    _restoreFuture = null;
    if (remoteError != null) throw remoteError;
  }

  Future<void> _clearLocalSession() async {
    await _credentialStore.delete();
    _session = null;
    _restored = true;
    _restoreFuture = null;
  }

  bool _isRejectedRefreshToken(http.Response response) {
    if (response.statusCode != 400 && response.statusCode != 401) {
      return false;
    }
    try {
      final decoded = _decodeObject(response.body);
      final code = decoded['error_code'] ?? decoded['code'];
      final detail =
          decoded['msg'] ??
          decoded['message'] ??
          decoded['error_description'] ??
          decoded['error'];
      final normalized = '$code $detail'.toLowerCase();
      return normalized.contains('invalid refresh token') ||
          normalized.contains('refresh_token_not_found') ||
          normalized.contains('refresh_token_already_used') ||
          normalized.contains('refresh token expired');
    } on LandAuthException {
      return false;
    }
  }

  Future<AuthSession> _saveSession(Map<String, dynamic> decoded) async {
    AuthSession session;
    try {
      session = AuthSession.fromJson(decoded);
    } on FormatException catch (error) {
      throw LandAuthException(
        'Invalid authentication response: ${error.message}',
      );
    }
    _session = session;
    _restored = true;
    await _credentialStore.write(jsonEncode(session.toJson()));
    return session;
  }

  Future<http.Response> _request(
    String method,
    String path, {
    Map<String, String>? query,
    Map<String, Object?>? body,
    String? accessToken,
  }) async {
    final uri = _supabaseUri;
    if (uri == null || _publishableKey.isEmpty) {
      throw const LandAuthException(
        'Configure LAND_SUPABASE_URL and LAND_SUPABASE_PUBLISHABLE_KEY to use accounts.',
      );
    }
    try {
      return await _client
          .send(
            http.Request(
                method,
                uri.replace(path: path, queryParameters: query),
              )
              ..headers.addAll({
                'accept': 'application/json',
                'apikey': _publishableKey,
                if (body != null) 'content-type': 'application/json',
                if (accessToken != null) 'authorization': 'Bearer $accessToken',
              })
              ..body = body == null ? '' : jsonEncode(body),
          )
          .then(http.Response.fromStream)
          .timeout(const Duration(seconds: 20));
    } on TimeoutException {
      throw const LandAuthException('The authentication request timed out.');
    } on http.ClientException catch (error) {
      throw LandAuthException(
        'Could not connect to Supabase: ${error.message}',
      );
    }
  }

  Map<String, dynamic> _decodeObject(String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map) return Map<String, dynamic>.from(decoded);
      throw const FormatException('Expected an object.');
    } on FormatException catch (error) {
      throw LandAuthException('Invalid Supabase response: ${error.message}');
    }
  }

  LandAuthException _error(http.Response response) {
    var message = 'Authentication failed (${response.statusCode}).';
    try {
      final decoded = _decodeObject(response.body);
      final detail =
          decoded['msg'] ?? decoded['message'] ?? decoded['error_description'];
      if (detail is String && detail.isNotEmpty) message = detail;
    } on LandAuthException {
      // Keep the HTTP status when the server does not return a JSON object.
    }
    return LandAuthException(message);
  }
}
