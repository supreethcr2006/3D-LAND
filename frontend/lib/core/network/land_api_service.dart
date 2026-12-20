import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

class LandApiException implements Exception {
  const LandApiException(this.message);

  final String message;

  @override
  String toString() => message;
}

class LandPlanningRequirements {
  const LandPlanningRequirements({
    required this.plotWidth,
    required this.plotLength,
    this.roadWidth = 4,
    this.setbackDistance = 1,
    this.openSpacePercentage = 10,
    this.preferredOrientation = 'auto',
    this.extrusionHeight = 0.5,
    this.buildingHeight,
    this.requestedPlotCount,
    this.landType,
    this.governmentRuleSet,
    this.planningArea = 'unknown',
  });

  final double plotWidth;
  final double plotLength;
  final double roadWidth;
  final double setbackDistance;
  final double openSpacePercentage;
  final String preferredOrientation;
  final double extrusionHeight;
  final double? buildingHeight;
  final int? requestedPlotCount;
  final String? landType;
  final String? governmentRuleSet;
  final String planningArea;

  Map<String, Object> toJson() => {
    'plot_width': plotWidth,
    'plot_length': plotLength,
    'road_width': roadWidth,
    'setback_distance': setbackDistance,
    'open_space_percentage': openSpacePercentage,
    'preferred_orientation': preferredOrientation,
    'extrusion_height': extrusionHeight,
    'planning_area': planningArea,
    if (buildingHeight case final height?) 'building_height': height,
    if (requestedPlotCount case final count?) 'requested_plot_count': count,
    if (landType != null && landType!.trim().isNotEmpty) 'land_type': landType!,
    if (governmentRuleSet != null && governmentRuleSet!.trim().isNotEmpty)
      'government_rule_set': governmentRuleSet!,
  };
}

class LandGenerationResult {
  const LandGenerationResult({
    required this.area,
    required this.perimeter,
    required this.boundary,
    required this.landId,
    required this.name,
    required this.modelDownloadUrl,
    required this.classification,
    this.layout,
  });

  final double area;
  final double perimeter;
  final List<List<double>> boundary;
  final String landId;
  final String name;
  final String modelDownloadUrl;
  final Map<String, dynamic> classification;
  final Map<String, dynamic>? layout;

  List<Map<String, dynamic>> get plots => _mapList(layout?['plots']);

  List<Map<String, dynamic>> get commonAreas =>
      _mapList(layout?['common_areas']);

  Map<String, dynamic>? get road => _mapValue(layout?['road']);

  Map<String, dynamic>? get setbacks => _mapValue(layout?['setbacks']);

  int get totalPlots =>
      (layout?['total_plots'] as num?)?.toInt() ?? plots.length;

  factory LandGenerationResult.fromJson(Map<String, dynamic> json) {
    final layoutValue = json['layout'];
    return LandGenerationResult(
      area: _number(json['area'], 'area'),
      perimeter: _number(json['perimeter'], 'perimeter'),
      boundary: _coordinateList(json['local_coordinates']),
      landId: _string(json['land_id'], 'land_id'),
      name: _string(json['name'], 'name'),
      modelDownloadUrl: _string(
        json['model_download_url'],
        'model_download_url',
      ),
      classification: _requiredMap(json['classification'], 'classification'),
      layout: layoutValue is Map
          ? Map<String, dynamic>.from(layoutValue)
          : null,
    );
  }
}

class LandApiService {
  LandApiService({http.Client? client, Uri? baseUri})
    : _client = client ?? http.Client(),
      _baseUri = baseUri ?? configuredBaseUri;

  static const _configuredUrl = String.fromEnvironment('LAND_API_BASE_URL');
  static const _generationTimeout = Duration(seconds: 150);

  static Uri get configuredBaseUri {
    if (_configuredUrl.isNotEmpty) {
      return Uri.parse(_configuredUrl);
    }
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return Uri.parse('http://10.0.2.2:8000');
    }
    return Uri.parse('http://localhost:8000');
  }

  static final instance = LandApiService();

  final http.Client _client;
  final Uri _baseUri;

  Future<LandGenerationResult> createLand({
    required List<List<double>> coordinates,
    required String name,
    required LandPlanningRequirements requirements,
  }) async {
    final response = await _client
        .post(
          _baseUri.resolve('/api/v1/lands'),
          headers: const {'content-type': 'application/json'},
          body: jsonEncode({
            'coordinates': coordinates,
            'coordinate_system': 'geographic',
            'crs': 'EPSG:4326',
            'name': name,
            ...requirements.toJson(),
          }),
        )
        .timeout(_generationTimeout);
    return _parseGenerationResponse(response);
  }

  Future<LandGenerationResult> createLandFromCsv({
    required String filename,
    required Uint8List bytes,
    required String name,
    required LandPlanningRequirements requirements,
  }) async {
    final request =
        http.MultipartRequest('POST', _baseUri.resolve('/api/v1/lands/upload'))
          ..fields['name'] = name
          ..fields.addAll(
            requirements.toJson().map(
              (key, value) => MapEntry(key, value.toString()),
            ),
          )
          ..files.add(
            http.MultipartFile.fromBytes('file', bytes, filename: filename),
          );
    final streamedResponse = await _client
        .send(request)
        .timeout(_generationTimeout);
    final response = await http.Response.fromStream(streamedResponse);
    return _parseGenerationResponse(response);
  }

  Future<Uint8List> downloadModel(String modelDownloadUrl) async {
    final uri = Uri.parse(modelDownloadUrl);
    final response = await _client
        .get(uri)
        .timeout(const Duration(seconds: 120));
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _errorFromResponse(response);
    }
    final bytes = response.bodyBytes;
    if (bytes.length < 12 ||
        bytes[0] != 0x67 ||
        bytes[1] != 0x6c ||
        bytes[2] != 0x54 ||
        bytes[3] != 0x46) {
      throw const LandApiException(
        'The backend response is not a valid binary GLB model.',
      );
    }
    return bytes;
  }

  LandGenerationResult _parseGenerationResponse(http.Response response) {
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _errorFromResponse(response);
    }
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is! Map<String, dynamic>) {
        throw const FormatException('Expected a JSON object.');
      }
      return LandGenerationResult.fromJson(decoded);
    } on FormatException catch (error) {
      throw LandApiException('Invalid response from backend: ${error.message}');
    } on TypeError catch (error) {
      throw LandApiException('Invalid response from backend: $error');
    }
  }

  LandApiException _errorFromResponse(http.Response response) {
    var message = 'Backend request failed (${response.statusCode}).';
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) {
        final detail = decoded['detail'];
        if (detail is String && detail.isNotEmpty) {
          message = detail;
        } else if (detail is List) {
          message = detail
              .whereType<Map>()
              .map((item) => item['msg']?.toString())
              .whereType<String>()
              .join('\n');
          if (message.isEmpty) {
            message = 'Request validation failed (${response.statusCode}).';
          }
        }
      }
    } on FormatException {
      // Keep the HTTP status as the actionable error for non-JSON responses.
    }
    return LandApiException(message);
  }
}

double _number(Object? value, String field) {
  if (value is num && value.isFinite) return value.toDouble();
  throw FormatException('Missing or invalid "$field".');
}

String _string(Object? value, String field) {
  if (value is String && value.isNotEmpty) return value;
  throw FormatException('Missing or invalid "$field".');
}

List<List<double>> _coordinateList(Object? value) {
  if (value is! List) {
    throw const FormatException('Missing local boundary coordinates.');
  }
  return value
      .map((coordinate) {
        if (coordinate is! List || coordinate.length != 2) {
          throw const FormatException('Invalid boundary coordinate pair.');
        }
        final x = coordinate[0];
        final y = coordinate[1];
        if (x is! num || y is! num || !x.isFinite || !y.isFinite) {
          throw const FormatException('Invalid boundary coordinate values.');
        }
        return [x.toDouble(), y.toDouble()];
      })
      .toList(growable: false);
}

List<Map<String, dynamic>> _mapList(Object? value) {
  if (value is! List) return const [];
  return value
      .whereType<Map>()
      .map((item) => Map<String, dynamic>.from(item))
      .toList(growable: false);
}

Map<String, dynamic>? _mapValue(Object? value) {
  return value is Map ? Map<String, dynamic>.from(value) : null;
}

Map<String, dynamic> _requiredMap(Object? value, String field) {
  if (value is Map) return Map<String, dynamic>.from(value);
  throw FormatException('Missing or invalid "$field".');
}
