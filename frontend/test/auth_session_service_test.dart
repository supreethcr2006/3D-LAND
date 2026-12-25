import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/auth_session_service.dart';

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
  final supabaseUri = Uri.parse('https://project.supabase.co');

  test(
    'creates one anonymous session and restores it from secure storage',
    () async {
      final store = MemoryCredentialStore();
      var signupRequests = 0;
      final service = AuthSessionService(
        client: MockClient((request) async {
          signupRequests++;
          expect(request.method, 'POST');
          expect(request.url.path, '/auth/v1/signup');
          expect(request.headers['apikey'], 'publishable-test-key');
          expect(jsonDecode(request.body), {'data': <String, Object?>{}});
          return http.Response(
            jsonEncode({
              'access_token': 'guest-access-token',
              'refresh_token': 'guest-refresh-token',
              'expires_in': 3600,
              'user': {'id': 'guest-1', 'is_anonymous': true},
            }),
            200,
          );
        }),
        credentialStore: store,
        supabaseUri: supabaseUri,
        publishableKey: 'publishable-test-key',
      );

      final tokens = await Future.wait([
        service.getAccessToken(),
        service.getAccessToken(),
      ]);

      expect(tokens, ['guest-access-token', 'guest-access-token']);
      expect(signupRequests, 1);
      expect(store.value, isNotNull);

      final restored = AuthSessionService(
        client: MockClient(
          (_) async => fail('A valid session should not refresh'),
        ),
        credentialStore: store,
        supabaseUri: supabaseUri,
        publishableKey: 'publishable-test-key',
      );
      expect(await restored.getAccessToken(), 'guest-access-token');
    },
  );

  test(
    'refreshes an expired guest session before returning an access token',
    () async {
      final store = MemoryCredentialStore()
        ..value = jsonEncode({
          'access_token': 'expired-access-token',
          'refresh_token': 'guest-refresh-token',
          'expires_at': DateTime.now()
              .subtract(const Duration(minutes: 1))
              .toUtc()
              .toIso8601String(),
          'user': {'id': 'guest-1', 'is_anonymous': true},
        });
      final service = AuthSessionService(
        client: MockClient((request) async {
          expect(request.method, 'POST');
          expect(request.url.path, '/auth/v1/token');
          expect(request.url.queryParameters['grant_type'], 'refresh_token');
          expect(jsonDecode(request.body), {
            'refresh_token': 'guest-refresh-token',
          });
          return http.Response(
            jsonEncode({
              'access_token': 'refreshed-access-token',
              'refresh_token': 'rotated-refresh-token',
              'expires_in': 3600,
              'user': {'id': 'guest-1', 'is_anonymous': true},
            }),
            200,
          );
        }),
        credentialStore: store,
        supabaseUri: supabaseUri,
        publishableKey: 'publishable-test-key',
      );

      expect(await service.getAccessToken(), 'refreshed-access-token');
      expect(
        jsonDecode(store.value!)['refresh_token'],
        'rotated-refresh-token',
      );
    },
  );

  test(
    'retains a guest session when token refresh temporarily fails',
    () async {
      final store = MemoryCredentialStore()
        ..value = jsonEncode({
          'access_token': 'expired-access-token',
          'refresh_token': 'guest-refresh-token',
          'expires_at': DateTime.now()
              .subtract(const Duration(minutes: 1))
              .toUtc()
              .toIso8601String(),
          'user': {'id': 'guest-1', 'is_anonymous': true},
        });
      final service = AuthSessionService(
        client: MockClient(
          (_) async => http.Response(
            jsonEncode({'message': 'Temporary service outage'}),
            503,
          ),
        ),
        credentialStore: store,
        supabaseUri: supabaseUri,
        publishableKey: 'publishable-test-key',
      );

      await expectLater(
        service.getAccessToken(),
        throwsA(isA<LandAuthException>()),
      );

      expect(store.value, isNotNull);
      expect(jsonDecode(store.value!)['refresh_token'], 'guest-refresh-token');
      expect(service.currentSession?.user['id'], 'guest-1');
    },
  );

  test(
    'shares concurrent guest token refreshes to preserve rotated tokens',
    () async {
      final store = MemoryCredentialStore()
        ..value = jsonEncode({
          'access_token': 'expired-access-token',
          'refresh_token': 'guest-refresh-token',
          'expires_at': DateTime.now()
              .subtract(const Duration(minutes: 1))
              .toUtc()
              .toIso8601String(),
          'user': {'id': 'guest-1', 'is_anonymous': true},
        });
      var refreshRequests = 0;
      final service = AuthSessionService(
        client: MockClient((_) async {
          final requestIndex = ++refreshRequests;
          await Future<void>.delayed(const Duration(milliseconds: 25));
          return http.Response(
            jsonEncode({
              'access_token': 'refreshed-access-$requestIndex',
              'refresh_token': 'rotated-refresh-$requestIndex',
              'expires_in': requestIndex == 1 ? 1 : 3600,
              'user': {'id': 'guest-1', 'is_anonymous': true},
            }),
            200,
          );
        }),
        credentialStore: store,
        supabaseUri: supabaseUri,
        publishableKey: 'publishable-test-key',
      );

      expect(
        (await service.restoreSession())?.accessToken,
        'refreshed-access-1',
      );
      await Future<void>.delayed(const Duration(milliseconds: 1100));
      final tokens = await Future.wait([
        service.getAccessToken(),
        service.getAccessToken(),
      ]);

      expect(tokens, ['refreshed-access-2', 'refreshed-access-2']);
      expect(refreshRequests, 2);
      expect(jsonDecode(store.value!)['refresh_token'], 'rotated-refresh-2');
    },
  );

  test(
    'does not replace a guest identity if refresh returns a different user',
    () async {
      final store = MemoryCredentialStore()
        ..value = jsonEncode({
          'access_token': 'expired-access-token',
          'refresh_token': 'guest-refresh-token',
          'expires_at': DateTime.now()
              .subtract(const Duration(minutes: 1))
              .toUtc()
              .toIso8601String(),
          'user': {'id': 'guest-1', 'is_anonymous': true},
        });
      final service = AuthSessionService(
        client: MockClient(
          (_) async => http.Response(
            jsonEncode({
              'access_token': 'other-user-token',
              'refresh_token': 'other-user-refresh',
              'expires_in': 3600,
              'user': {'id': 'guest-2', 'is_anonymous': true},
            }),
            200,
          ),
        ),
        credentialStore: store,
        supabaseUri: supabaseUri,
        publishableKey: 'publishable-test-key',
      );

      await expectLater(
        service.getAccessToken(),
        throwsA(isA<LandAuthException>()),
      );

      expect(jsonDecode(store.value!)['refresh_token'], 'guest-refresh-token');
      expect(service.currentSession?.user['id'], 'guest-1');
    },
  );

  test(
    'does not require Supabase for legacy unauthenticated API use',
    () async {
      final service = AuthSessionService(
        client: MockClient((_) async => fail('No request expected')),
        credentialStore: MemoryCredentialStore(),
      );

      expect(await service.getAccessToken(), isNull);
    },
  );
}
