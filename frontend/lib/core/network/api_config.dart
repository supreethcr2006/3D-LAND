import 'package:flutter/foundation.dart';

const _configuredUrl = String.fromEnvironment('LAND_API_BASE_URL');
const _configuredEnvironment = String.fromEnvironment(
  'LAND_API_ENV',
  defaultValue: 'auto',
);

Uri get configuredApiUri {
  if (_configuredUrl.isNotEmpty) {
    final uri = Uri.tryParse(_configuredUrl);
    if (uri == null ||
        !{'http', 'https'}.contains(uri.scheme) ||
        !uri.hasAuthority ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty) {
      throw StateError(
        'LAND_API_BASE_URL must be an absolute HTTP or HTTPS URL.',
      );
    }
    if (_configuredEnvironment == 'production' && uri.scheme != 'https') {
      throw StateError('Production LAND_API_BASE_URL must use HTTPS.');
    }
    return uri;
  }

  if (_configuredEnvironment == 'production') {
    throw StateError(
      'LAND_API_BASE_URL is required when LAND_API_ENV=production.',
    );
  }
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
    if (_configuredEnvironment == 'physical') {
      throw StateError(
        'LAND_API_BASE_URL is required for physical Android devices.',
      );
    }
    return Uri.parse('http://10.0.2.2:8000');
  }
  return Uri.parse('http://localhost:8000');
}

bool isLoopbackHost(String host) =>
    {'localhost', '127.0.0.1', '::1', '[::1]'}.contains(host);

bool isPrivateIpv4Host(String host) {
  final parts = host.split('.');
  if (parts.length != 4) return false;
  final octets = parts.map(int.tryParse).toList();
  if (octets.any((value) => value == null)) return false;
  final values = octets.cast<int>();
  return values[0] == 10 ||
      (values[0] == 172 && values[1] >= 16 && values[1] <= 31) ||
      (values[0] == 192 && values[1] == 168) ||
      (values[0] == 169 && values[1] == 254);
}

bool isLocalDevelopmentHost(String host) =>
    isLoopbackHost(host) || isPrivateIpv4Host(host);
