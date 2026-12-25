import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/auth_session_service.dart';
import 'package:landgen_3d/core/network/auth_startup_controller.dart';

class MemoryCredentialStore implements AuthCredentialStore {
  String? value;

  @override
  Future<String?> read() async => value;

  @override
  Future<void> write(String value) async {
    this.value = value;
  }

  @override
  Future<void> delete() async {
    value = null;
  }
}

void main() {
  final apiUri = Uri.parse('http://127.0.0.1:8000');

  test('creates one local guest session and restores it securely', () async {
    final store = MemoryCredentialStore();
    var sessionRequests = 0;
    final service = AuthSessionService(
      client: MockClient((request) async {
        sessionRequests++;
        expect(request.method, 'POST');
        expect(request.url, apiUri.replace(path: '/api/v1/auth/guest'));
        expect(jsonDecode(request.body), isEmpty);
        return http.Response(
          jsonEncode({
            'access_token': 'guest-access-token',
            'refresh_token': 'guest-refresh-token',
            'expires_in': 900,
            'user': {'id': 'guest-1', 'is_guest': true},
          }),
          201,
        );
      }),
      credentialStore: store,
      apiUri: apiUri,
    );

    final tokens = await Future.wait([
      service.getAccessToken(),
      service.getAccessToken(),
    ]);

    expect(tokens, ['guest-access-token', 'guest-access-token']);
    expect(sessionRequests, 1);
    expect(store.value, isNotNull);

    final restored = AuthSessionService(
      client: MockClient((_) async => fail('No request expected')),
      credentialStore: store,
      apiUri: apiUri,
    );
    expect(await restored.getAccessToken(), 'guest-access-token');
  });

  test(
    'replaces a stale Supabase session with a local guest session',
    () async {
      final store = MemoryCredentialStore()
        ..value = jsonEncode({
          'access_token': 'old-supabase-access-token',
          'refresh_token': 'old-supabase-refresh-token',
          'expires_at': DateTime.now()
              .add(const Duration(hours: 1))
              .toUtc()
              .toIso8601String(),
          'user': {'id': 'old-user', 'is_anonymous': true},
        });
      var guestRequests = 0;
      final service = AuthSessionService(
        client: MockClient((request) async {
          guestRequests++;
          expect(request.url, apiUri.replace(path: '/api/v1/auth/guest'));
          return http.Response(
            jsonEncode({
              'access_token': 'local-access-token',
              'refresh_token': 'local-refresh-token',
              'expires_in': 900,
              'user': {'id': 'local-user', 'is_guest': true},
            }),
            201,
          );
        }),
        credentialStore: store,
        apiUri: apiUri,
      );

      expect(await service.getAccessToken(), 'local-access-token');
      expect(guestRequests, 1);
      expect(jsonDecode(store.value!)['user']['id'], 'local-user');
    },
  );

  test(
    'refreshes an expired local guest token and rotates credentials',
    () async {
      final store = MemoryCredentialStore()
        ..value = jsonEncode({
          'access_token': 'expired-access-token',
          'refresh_token': 'guest-refresh-token',
          'expires_at': DateTime.now()
              .subtract(const Duration(minutes: 1))
              .toUtc()
              .toIso8601String(),
          'user': {'id': 'guest-1', 'is_guest': true},
        });
      final service = AuthSessionService(
        client: MockClient((request) async {
          expect(request.method, 'POST');
          expect(request.url, apiUri.replace(path: '/api/v1/auth/refresh'));
          expect(jsonDecode(request.body), {
            'refresh_token': 'guest-refresh-token',
          });
          return http.Response(
            jsonEncode({
              'access_token': 'refreshed-access-token',
              'refresh_token': 'rotated-refresh-token',
              'expires_in': 900,
              'user': {'id': 'guest-1', 'is_guest': true},
            }),
            200,
          );
        }),
        credentialStore: store,
        apiUri: apiUri,
      );

      expect(await service.getAccessToken(), 'refreshed-access-token');
      expect(
        jsonDecode(store.value!)['refresh_token'],
        'rotated-refresh-token',
      );
    },
  );

  test('retains the current session on a transient refresh failure', () async {
    final store = MemoryCredentialStore()
      ..value = jsonEncode({
        'access_token': 'expired-access-token',
        'refresh_token': 'guest-refresh-token',
        'expires_at': DateTime.now()
            .subtract(const Duration(minutes: 1))
            .toUtc()
            .toIso8601String(),
        'user': {'id': 'guest-1', 'is_guest': true},
      });
    final service = AuthSessionService(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({'detail': 'Temporary service outage'}),
          503,
        ),
      ),
      credentialStore: store,
      apiUri: apiUri,
    );

    await expectLater(
      service.getAccessToken(),
      throwsA(isA<LandAuthException>()),
    );

    expect(store.value, isNotNull);
    expect(jsonDecode(store.value!)['refresh_token'], 'guest-refresh-token');
    expect(service.currentSession?.user['id'], 'guest-1');
  });

  test('logout sends the bearer token and clears saved credentials', () async {
    final store = MemoryCredentialStore()
      ..value = jsonEncode({
        'access_token': 'guest-access-token',
        'refresh_token': 'guest-refresh-token',
        'expires_at': DateTime.now()
            .add(const Duration(hours: 1))
            .toUtc()
            .toIso8601String(),
        'user': {'id': 'guest-1', 'is_guest': true},
      });
    final service = AuthSessionService(
      client: MockClient((request) async {
        expect(request.url, apiUri.replace(path: '/api/v1/auth/logout'));
        expect(request.headers['authorization'], 'Bearer guest-access-token');
        return http.Response('', 204);
      }),
      credentialStore: store,
      apiUri: apiUri,
    );

    await service.restoreSession();
    await service.signOut();

    expect(store.value, isNull);
    expect(service.currentSession, isNull);
  });

  test(
    'startup reports local guest-session failure without blocking retry',
    () async {
      final service = AuthSessionService(
        client: MockClient(
          (_) async => http.Response(
            jsonEncode({'detail': 'Local storage unavailable'}),
            503,
          ),
        ),
        credentialStore: MemoryCredentialStore(),
        apiUri: apiUri,
      );
      final controller = AuthStartupController(service);

      await controller.start();

      expect(controller.status, AuthStartupStatus.unavailable);
      expect(controller.message, contains('Local guest session'));

      await controller.retry();
      expect(controller.status, AuthStartupStatus.unavailable);
      controller.dispose();
    },
  );
}
