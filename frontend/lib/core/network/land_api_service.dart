import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'auth_session_service.dart';
import 'api_config.dart' as api_config;

const conceptualBuildingHeightMeters = 4.0;

class LandApiException implements Exception {
  const LandApiException(this.message);

  final String message;

  @override
  String toString() => message;
}

class MixedPlotCategory {
  const MixedPlotCategory({
    required this.name,
    required this.width,
    required this.length,
    required this.quantity,
  });

  final String name;
  final double width;
  final double length;
  final int quantity;

  Map<String, Object?> toJson() => {
    'name': name,
    'width': width,
    'length': length,
    'quantity': quantity,
  };
}

class LandPlanningRequirements {
  const LandPlanningRequirements({
    this.plotWidth,
    this.plotLength,
    this.roadWidth = 4,
    this.setbackDistance = 1,
    this.openSpacePercentage = 10,
    this.roadNetworkPreference = 'auto',
    this.preferredOrientation = 'auto',
    this.planningMode = 'automatic',
    this.optimizationObjective = 'balanced_development',
    this.extrusionHeight = 0.5,
    this.buildingHeight = conceptualBuildingHeightMeters,
    this.requestedPlotCount,
    this.landType,
    this.governmentRuleSet,
    this.planningArea = 'unknown',
    this.minimumPlotCount,
    this.maximumPlotCount,
    this.minPlotArea,
    this.maxPlotArea,
    this.planningConstraints,
  });

  final double? plotWidth;
  final double? plotLength;
  final double roadWidth;
  final double setbackDistance;
  final double openSpacePercentage;
  final String roadNetworkPreference;
  final String preferredOrientation;
  final String planningMode;
  final String optimizationObjective;
  final double extrusionHeight;
  final double? buildingHeight;
  final int? requestedPlotCount;
  final String? landType;
  final String? governmentRuleSet;
  final String planningArea;
  final int? minimumPlotCount;
  final int? maximumPlotCount;
  final double? minPlotArea;
  final double? maxPlotArea;
  final Map<String, Object?>? planningConstraints;

  bool get _derivePlanningProfiles =>
      planningMode == 'automatic' && plotWidth == null && plotLength == null;

  Map<String, Object?> toJson() => {
    if (plotWidth case final width?) 'plot_width': width,
    if (plotLength case final length?) 'plot_length': length,
    if (!_derivePlanningProfiles) 'road_width': roadWidth,
    if (!_derivePlanningProfiles) 'setback_distance': setbackDistance,
    if (!_derivePlanningProfiles) 'open_space_percentage': openSpacePercentage,
    'road_network_preference': roadNetworkPreference,
    'preferred_orientation': preferredOrientation,
    'planning_mode': planningMode,
    'optimization_objective': optimizationObjective,
    'extrusion_height': extrusionHeight,
    'planning_area': planningArea,
    if (buildingHeight case final height?) 'building_height': height,
    if (requestedPlotCount case final count?) 'requested_plot_count': count,
    if (landType != null && landType!.trim().isNotEmpty) 'land_type': landType!,
    if (governmentRuleSet != null && governmentRuleSet!.trim().isNotEmpty)
      'government_rule_set': governmentRuleSet!,
    if (minimumPlotCount case final count?) 'minimum_plot_count': count,
    if (maximumPlotCount case final count?) 'maximum_plot_count': count,
    if (minPlotArea case final area?) 'min_plot_area': area,
    if (maxPlotArea case final area?) 'max_plot_area': area,
    if (planningConstraints case final constraints?)
      'planning_constraints': constraints,
  };

  Map<String, String> toMultipartFields() => toJson().map(
    (key, value) =>
        MapEntry(key, value is Map ? jsonEncode(value) : value.toString()),
  );

  LandPlanningRequirements copyWith({
    String? roadNetworkPreference,
    String? preferredOrientation,
    String? planningMode,
    String? optimizationObjective,
  }) => LandPlanningRequirements(
    plotWidth: plotWidth,
    plotLength: plotLength,
    roadWidth: roadWidth,
    setbackDistance: setbackDistance,
    openSpacePercentage: openSpacePercentage,
    roadNetworkPreference:
        roadNetworkPreference ?? this.roadNetworkPreference,
    preferredOrientation: preferredOrientation ?? this.preferredOrientation,
    planningMode: planningMode ?? this.planningMode,
    optimizationObjective: optimizationObjective ?? this.optimizationObjective,
    extrusionHeight: extrusionHeight,
    buildingHeight: buildingHeight,
    requestedPlotCount: requestedPlotCount,
    landType: landType,
    governmentRuleSet: governmentRuleSet,
    planningArea: planningArea,
    minimumPlotCount: minimumPlotCount,
    maximumPlotCount: maximumPlotCount,
    minPlotArea: minPlotArea,
    maxPlotArea: maxPlotArea,
    planningConstraints: planningConstraints,
  );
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
    this.projectId,
    this.layoutId,
    this.layoutVersion,
  });

  final double area;
  final double perimeter;
  final List<List<double>> boundary;
  final String landId;
  final String name;
  final String modelDownloadUrl;
  final Map<String, dynamic> classification;
  final Map<String, dynamic>? layout;
  final String? projectId;
  final String? layoutId;
  final int? layoutVersion;

  List<Map<String, dynamic>> get plots => _mapList(layout?['plots'], 'plots');

  List<Map<String, dynamic>> get commonAreas =>
      _mapList(layout?['common_areas'], 'common_areas');

  Map<String, dynamic>? get road => _mapValue(layout?['road'], 'road');

  Map<String, dynamic>? get setbacks =>
      _mapValue(layout?['setbacks'], 'setbacks');

  int get totalPlots {
    final value = layout?['total_plots'];
    if (value == null) return plots.length;
    if (value is num &&
        value.isFinite &&
        value >= 0 &&
        value == value.toInt()) {
      return value.toInt();
    }
    throw const FormatException('Invalid "total_plots" in layout.');
  }

  factory LandGenerationResult.fromJson(Map<String, dynamic> json) {
    final layoutValue = json['layout'];
    final result = LandGenerationResult(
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
          : layoutValue == null
          ? null
          : throw const FormatException('Invalid "layout".'),
      projectId: _optionalString(json['project_id'], 'project_id'),
      layoutId: _optionalString(json['layout_id'], 'layout_id'),
      layoutVersion: _optionalInt(json['layout_version'], 'layout_version'),
    );
    if (result.layout != null) {
      result.plots;
      result.commonAreas;
      result.road;
      result.setbacks;
      result.totalPlots;
    }
    return result;
  }
}

class LandProject {
  const LandProject({
    required this.id,
    required this.name,
    required this.status,
    this.description,
    this.location,
    this.intendedLandUse,
    this.inputMethod,
    this.selectedLayoutId,
    this.createdAt,
    this.updatedAt,
  });

  final String id;
  final String name;
  final String status;
  final String? description;
  final String? location;
  final String? intendedLandUse;
  final String? inputMethod;
  final String? selectedLayoutId;
  final DateTime? createdAt;
  final DateTime? updatedAt;

  factory LandProject.fromJson(Map<String, dynamic> json) => LandProject(
    id: _string(json['id'], 'project id'),
    name: _string(json['name'], 'project name'),
    status: _string(json['status'], 'project status'),
    description: _nullableString(json['description'], 'project description'),
    location: _nullableString(json['location'], 'project location'),
    intendedLandUse: _nullableString(
      json['intended_land_use'],
      'intended_land_use',
    ),
    inputMethod: _nullableString(json['input_method'], 'input_method'),
    selectedLayoutId: _optionalString(
      json['selected_layout_id'],
      'selected_layout_id',
    ),
    createdAt: _optionalDateTime(json['created_at'], 'created_at'),
    updatedAt: _optionalDateTime(json['updated_at'], 'updated_at'),
  );
}

class LandProjectAsset {
  const LandProjectAsset({
    required this.id,
    required this.fileType,
    required this.fileName,
    required this.fileSize,
    required this.contentType,
    this.layoutId,
  });

  final String id;
  final String? layoutId;
  final String fileType;
  final String fileName;
  final int fileSize;
  final String contentType;

  factory LandProjectAsset.fromJson(Map<String, dynamic> json) {
    final size = json['file_size'];
    if (size is! int || size < 0) {
      throw const FormatException('Invalid project asset file size.');
    }
    return LandProjectAsset(
      id: _string(json['id'], 'asset id'),
      layoutId: _optionalString(json['layout_id'], 'asset layout id'),
      fileType: _string(json['file_type'], 'asset file type'),
      fileName: _string(json['file_name'], 'asset file name'),
      fileSize: size,
      contentType: _string(json['content_type'], 'asset content type'),
    );
  }
}

class LandApiService {
  LandApiService({
    http.Client? client,
    Uri? baseUri,
    Future<String?> Function()? accessTokenProvider,
    bool autoCreateProjects = false,
    Duration requestTimeout = const Duration(seconds: 30),
    Duration generationTimeout = const Duration(seconds: 150),
    Duration downloadTimeout = const Duration(seconds: 120),
    bool requireAuthenticatedMutations = false,
  }) : _client = client ?? http.Client(),
       _baseUri = baseUri ?? configuredBaseUri,
       _accessTokenProvider = accessTokenProvider,
       _autoCreateProjects = autoCreateProjects,
       _requestTimeout = requestTimeout,
       _generationTimeout = generationTimeout,
       _downloadTimeout = downloadTimeout,
       _requireAuthenticatedMutations = requireAuthenticatedMutations;

  static Uri get configuredBaseUri {
    final uri = api_config.configuredApiUri;
    if (uri.scheme == 'http' && !api_config.isLocalDevelopmentHost(uri.host)) {
      throw StateError(
        'LAND_API_BASE_URL must use HTTPS outside local development.',
      );
    }
    return uri;
  }

  static final instance = LandApiService(
    accessTokenProvider: AuthSessionService.instance.getAccessToken,
    autoCreateProjects: true,
    requireAuthenticatedMutations: true,
  );

  final http.Client _client;
  final Uri _baseUri;
  final Future<String?> Function()? _accessTokenProvider;
  final bool _autoCreateProjects;
  final Duration _requestTimeout;
  final Duration _generationTimeout;
  final Duration _downloadTimeout;
  final bool _requireAuthenticatedMutations;

  Future<bool> checkBackendHealth() async {
    final response = await _getUri(
      _baseUri.resolve('/health'),
      timeout: const Duration(seconds: 5),
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      return false;
    }
    try {
      final body = jsonDecode(response.body);
      return body is Map && body['status'] == 'healthy';
    } catch (_) {
      return false;
    }
  }

  Future<String> _requireMutationToken() async {
    if (!_requireAuthenticatedMutations) return '';
    final token = await _accessTokenProvider?.call();
    if (token == null || token.isEmpty) {
      throw const LandApiException(
        'Secure guest session unavailable. Authenticated project access is disabled.',
      );
    }
    return token;
  }

  Future<LandGenerationResult> createLand({
    required List<List<double>> coordinates,
    required String name,
    required LandPlanningRequirements requirements,
    String? projectId,
    String? inputMethod,
  }) async {
    final accessToken = await _generationAccessToken(projectId);
    final skipAuthLookup =
        _autoCreateProjects && projectId == null && accessToken == null;
    final resolvedProjectId = await _projectForGeneration(
      name,
      projectId,
      requirements.landType,
      accessToken: accessToken,
    );
    final response = await _postJson(
      '/api/v1/lands',
      {
        ..._geographicCoordinates(coordinates),
        'name': name,
        ...requirements.toJson(),
        if (resolvedProjectId != null) 'project_id': resolvedProjectId,
        if (inputMethod != null) 'input_method': inputMethod,
      },
      timeout: _generationTimeout,
      accessToken: accessToken,
      skipAuthLookup: skipAuthLookup,
    );
    return _parseGenerationResponse(response);
  }

  Future<Map<String, dynamic>> classifyLand({
    required List<List<double>> coordinates,
    double? relativeTolerance,
    double? elongatedAspectRatio,
    int? complexVertexThreshold,
    double? smallAreaMax,
    double? largeAreaMin,
  }) async {
    final response = await _postJson('/api/v1/lands/classify', {
      ..._geographicCoordinates(coordinates),
      if (relativeTolerance != null) 'relative_tolerance': relativeTolerance,
      if (elongatedAspectRatio != null)
        'elongated_aspect_ratio': elongatedAspectRatio,
      if (complexVertexThreshold != null)
        'complex_vertex_threshold': complexVertexThreshold,
      if (smallAreaMax != null) 'small_area_max': smallAreaMax,
      if (largeAreaMin != null) 'large_area_min': largeAreaMin,
    });
    return _parseObjectResponse(response);
  }

  Future<Map<String, dynamic>> recommendLayout({
    required List<List<double>> coordinates,
    required String name,
    required LandPlanningRequirements requirements,
    String? landId,
    String? projectId,
  }) async {
    if (projectId != null && _requireAuthenticatedMutations) {
      await _requireMutationToken();
    }
    final response = await _postJson('/api/v1/lands/recommendations', {
      ..._geographicCoordinates(coordinates),
      if (landId != null) 'land_id': landId,
      if (projectId != null) 'project_id': projectId,
      'name': name,
      ...requirements.toJson(),
    }, timeout: _generationTimeout);
    return _parseObjectResponse(response);
  }

  Future<Map<String, dynamic>> validateLayout({
    required List<List<double>> landBoundary,
    required Map<String, dynamic> layout,
    Map<String, Object?>? planningConstraints,
    String? projectId,
    String? layoutId,
  }) async {
    if ((projectId != null || layoutId != null) &&
        _requireAuthenticatedMutations) {
      await _requireMutationToken();
    }
    final response = await _postJson('/api/v1/planning/validate-layout', {
      'land_boundary': landBoundary,
      'coordinate_system': 'local_meters',
      'units': 'meters',
      'layout': layout,
      if (projectId != null) 'project_id': projectId,
      if (layoutId != null) 'layout_id': layoutId,
      if (planningConstraints != null)
        'planning_constraints': planningConstraints,
    });
    return _parseObjectResponse(response);
  }

  Future<LandGenerationResult> generateMixedLayout({
    required List<List<double>> coordinates,
    required List<MixedPlotCategory> categories,
    required double roadWidth,
    required double setbackDistance,
    required double openSpacePercentage,
    double buildingHeight = conceptualBuildingHeightMeters,
    String preferredOrientation = 'auto',
    String roadNetworkPreference = 'auto',
    String? projectId,
  }) async {
    if (projectId != null && _requireAuthenticatedMutations) {
      await _requireMutationToken();
    }
    final response = await _postJson('/api/v1/layouts/mixed', {
      ..._geographicCoordinates(coordinates),
      'categories': categories.map((category) => category.toJson()).toList(),
      'road_width': roadWidth,
      'setback_distance': setbackDistance,
      'open_space_percentage': openSpacePercentage,
      'building_height': buildingHeight,
      'road_network_preference': roadNetworkPreference,
      'preferred_orientation': preferredOrientation,
      if (projectId != null) 'project_id': projectId,
    }, timeout: _generationTimeout);
    return _parseGenerationResponse(response);
  }

  Future<LandGenerationResult> customizeLayout({
    required List<List<double>> landBoundary,
    required Map<String, dynamic> layout,
    required String plotId,
    required double width,
    required double length,
    bool locked = false,
    String? projectId,
  }) async {
    if (projectId != null && _requireAuthenticatedMutations) {
      await _requireMutationToken();
    }
    final response = await _postJson('/api/v1/layouts/adaptive/customize', {
      'land_boundary': landBoundary,
      'layout': layout,
      'plot_id': plotId,
      'width': width,
      'length': length,
      'locked': locked,
      if (projectId != null) 'project_id': projectId,
    }, timeout: _generationTimeout);
    return _parseGenerationResponse(response);
  }

  Future<Map<String, dynamic>> compareLayouts({
    required List<List<double>> landBoundary,
    required List<Map<String, dynamic>> layouts,
    Map<String, Object?>? planningConstraints,
    String? projectId,
  }) async {
    if (projectId != null && _requireAuthenticatedMutations) {
      await _requireMutationToken();
    }
    final response = await _postJson('/api/v1/lands/compare-layouts', {
      'land_boundary': landBoundary,
      'coordinate_system': 'local_meters',
      'units': 'meters',
      'layouts': layouts,
      if (projectId != null) 'project_id': projectId,
      if (planningConstraints != null)
        'planning_constraints': planningConstraints,
    });
    return _parseObjectResponse(response);
  }

  Future<List<String>> getPlanningRuleSets() async {
    final response = await _get('/api/v1/planning/rule-sets');
    final body = _parseObjectResponse(response);
    final values = body['rule_sets'];
    if (values is! List ||
        values.isEmpty ||
        values.any((value) => value is! String)) {
      throw const LandApiException(
        'Invalid planning rule-set list returned by backend.',
      );
    }
    return values.cast<String>();
  }

  Future<Map<String, dynamic>> getPlanningRuleSet(String ruleSet) async {
    final encodedRuleSet = Uri.encodeComponent(ruleSet);
    final response = await _get('/api/v1/planning/rule-sets/$encodedRuleSet');
    final body = _parseObjectResponse(response);
    if (body['rule_set'] != ruleSet) {
      throw const LandApiException(
        'The backend returned a different planning rule set.',
      );
    }
    return body;
  }

  Future<LandGenerationResult> createLandFromCsv({
    required String filename,
    required Uint8List bytes,
    required String name,
    required LandPlanningRequirements requirements,
    String? projectId,
  }) async {
    final accessToken = await _generationAccessToken(projectId);
    final skipAuthLookup =
        _autoCreateProjects && projectId == null && accessToken == null;
    final resolvedProjectId = await _projectForGeneration(
      name,
      projectId,
      requirements.landType,
      accessToken: accessToken,
    );
    final request =
        http.MultipartRequest('POST', _baseUri.resolve('/api/v1/lands/upload'))
          ..fields['name'] = name
          ..headers['accept'] = 'application/json'
          ..fields.addAll(requirements.toMultipartFields())
          ..fields.addAll({
            if (resolvedProjectId != null) 'project_id': resolvedProjectId,
          })
          ..files.add(
            http.MultipartFile.fromBytes('file', bytes, filename: filename),
          );
    final streamedResponse = await _sendMultipart(
      request,
      accessToken: accessToken,
      skipAuthLookup: skipAuthLookup,
    );
    final response = await _readResponseBody(streamedResponse);
    return _parseGenerationResponse(response);
  }

  Future<String?> _projectForGeneration(
    String name,
    String? projectId,
    String? intendedLandUse, {
    String? accessToken,
  }) async {
    if (projectId != null || !_autoCreateProjects) return projectId;
    if (accessToken == null) return null;
    final project = await _createProject(
      name: name,
      intendedLandUse: intendedLandUse,
      accessToken: accessToken,
    );
    return project.id;
  }

  Future<String?> _generationAccessToken(String? projectId) async {
    if (projectId != null) {
      return _requireAuthenticatedMutations
          ? _requireMutationToken()
          : _accessTokenProvider?.call();
    }
    if (!_autoCreateProjects) return null;
    try {
      return await _accessTokenProvider?.call().timeout(
        const Duration(seconds: 8),
      );
    } on LandAuthException {
      return null;
    } on TimeoutException {
      return null;
    }
  }

  Future<LandProject> createProject({
    required String name,
    String? description,
    String? location,
    String? intendedLandUse,
  }) async {
    final token = await _requireMutationToken();
    return _createProject(
      name: name,
      description: description,
      location: location,
      intendedLandUse: intendedLandUse,
      accessToken: token,
    );
  }

  Future<LandProject> updateProject({
    required String projectId,
    String? name,
    String? description,
    String? location,
    String? intendedLandUse,
  }) async {
    final token = await _requireMutationToken();
    final response = await _sendWithTimeout(
      _client.patch(
        _baseUri.resolve('/api/v1/projects/${Uri.encodeComponent(projectId)}'),
        headers: {
          'accept': 'application/json',
          'content-type': 'application/json',
          if (token.isNotEmpty) 'authorization': 'Bearer $token',
        },
        body: jsonEncode({
          if (name != null) 'name': name,
          if (description != null) 'description': description,
          if (location != null) 'location': location,
          if (intendedLandUse != null) 'intended_land_use': intendedLandUse,
        }),
      ),
      _requestTimeout,
    );
    return LandProject.fromJson(_parseObjectResponse(response));
  }

  Future<LandProject> _createProject({
    required String name,
    String? description,
    String? location,
    String? intendedLandUse,
    required String accessToken,
  }) async {
    final response = await _postJson(
      '/api/v1/projects',
      {
        'name': name,
        if (description != null) 'description': description,
        if (location != null) 'location': location,
        if (intendedLandUse != null) 'intended_land_use': intendedLandUse,
      },
      accessToken: accessToken,
      skipAuthLookup: true,
    );
    return LandProject.fromJson(_parseObjectResponse(response));
  }

  Future<List<LandProject>> listProjects() async {
    await _requireMutationToken();
    final response = await _get('/api/v1/projects');
    final body = _parseObjectResponse(response);
    final values = body['projects'];
    if (values is! List) {
      throw const LandApiException('Invalid project list returned by backend.');
    }
    try {
      return values
          .map(
            (value) => value is Map
                ? LandProject.fromJson(Map<String, dynamic>.from(value))
                : throw const FormatException('Invalid project record.'),
          )
          .toList(growable: false);
    } on FormatException catch (error) {
      throw LandApiException('Invalid project response: ${error.message}');
    }
  }

  Future<Map<String, dynamic>> getProject(String projectId) async {
    await _requireMutationToken();
    final response = await _get(
      '/api/v1/projects/${Uri.encodeComponent(projectId)}',
    );
    return _parseObjectResponse(response);
  }

  Future<void> selectProjectLayout({
    required String projectId,
    required String layoutId,
  }) async {
    final token = await _requireMutationToken();
    final response = await _sendWithTimeout(
      _client.patch(
        _baseUri.resolve(
          '/api/v1/projects/${Uri.encodeComponent(projectId)}/layouts/'
          '${Uri.encodeComponent(layoutId)}/select',
        ),
        headers: {
          'accept': 'application/json',
          if (token.isNotEmpty) 'authorization': 'Bearer $token',
        },
      ),
      _requestTimeout,
    );
    final body = _parseObjectResponse(response);
    if (body['selected_layout_id'] != layoutId) {
      throw const LandApiException(
        'The backend did not confirm the selected project layout.',
      );
    }
  }

  Future<List<LandProjectAsset>> listProjectAssets(String projectId) async {
    await _requireMutationToken();
    final response = await _get(
      '/api/v1/projects/${Uri.encodeComponent(projectId)}/assets',
    );
    final body = _parseObjectResponse(response);
    final values = body['assets'];
    if (values is! List) {
      throw const LandApiException(
        'Invalid project assets returned by backend.',
      );
    }
    try {
      return values
          .map(
            (value) => value is Map
                ? LandProjectAsset.fromJson(Map<String, dynamic>.from(value))
                : throw const FormatException('Invalid project asset record.'),
          )
          .toList(growable: false);
    } on FormatException catch (error) {
      throw LandApiException(
        'Invalid project asset response: ${error.message}',
      );
    }
  }

  Future<Uint8List> downloadProjectAsset(
    String projectId,
    String assetId,
  ) async {
    await _requireMutationToken();
    final response = await _getUri(
      _baseUri.resolve(
        '/api/v1/projects/${Uri.encodeComponent(projectId)}/assets/'
        '${Uri.encodeComponent(assetId)}/download',
      ),
      timeout: _downloadTimeout,
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _errorFromResponse(response);
    }
    return response.bodyBytes;
  }

  Future<LandGenerationResult> getProjectLayout(
    String projectId,
    String layoutId,
  ) async {
    await _requireMutationToken();
    final response = await _get(
      '/api/v1/projects/${Uri.encodeComponent(projectId)}/layouts/'
      '${Uri.encodeComponent(layoutId)}',
    );
    return _parseGenerationResponse(response);
  }

  Future<void> deleteProject(String projectId) async {
    await _requireMutationToken();
    final token = await _accessTokenProvider?.call();
    try {
      final response = await _client
          .delete(
            _baseUri.resolve(
              '/api/v1/projects/${Uri.encodeComponent(projectId)}',
            ),
            headers: {
              'accept': 'application/json',
              if (token != null) 'authorization': 'Bearer $token',
            },
          )
          .timeout(_requestTimeout);
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw _errorFromResponse(response);
      }
    } on TimeoutException {
      throw LandApiException(
        'Backend request timed out after ${_requestTimeout.inSeconds} seconds.',
      );
    } on http.ClientException catch (error) {
      throw LandApiException(
        'Could not connect to the backend: ${error.message}',
      );
    }
  }

  Future<Uint8List> downloadModel(String modelDownloadUrl) async {
    await _requireMutationToken();
    final uri = _resolveModelUri(modelDownloadUrl);
    final response = await _getUri(uri, timeout: _downloadTimeout);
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

  Future<http.Response> _postJson(
    String path,
    Map<String, Object?> body, {
    Duration? timeout,
    String? accessToken,
    bool skipAuthLookup = false,
  }) async {
    final token = skipAuthLookup
        ? accessToken
        : accessToken ?? await _accessTokenProvider?.call();
    return _sendWithTimeout(
      _client.post(
        _baseUri.resolve(path),
        headers: {
          'accept': 'application/json',
          'content-type': 'application/json',
          if (token != null) 'authorization': 'Bearer $token',
        },
        body: jsonEncode(body),
      ),
      timeout ?? _requestTimeout,
    );
  }

  Future<http.Response> _get(String path) =>
      _getUri(_baseUri.resolve(path), timeout: _requestTimeout);

  Future<http.Response> _getUri(Uri uri, {required Duration timeout}) async {
    final token = await _accessTokenProvider?.call();
    return _sendWithTimeout(
      _client.get(
        uri,
        headers: {
          'accept': 'application/json',
          if (token != null) 'authorization': 'Bearer $token',
        },
      ),
      timeout,
    );
  }

  Future<http.Response> _sendWithTimeout(
    Future<http.Response> response,
    Duration timeout,
  ) async {
    try {
      return await response.timeout(timeout);
    } on TimeoutException {
      throw LandApiException(
        'Backend request timed out after ${timeout.inSeconds} seconds.',
      );
    } on http.ClientException catch (error) {
      throw LandApiException(
        'Could not connect to the backend: ${error.message}',
      );
    }
  }

  Future<http.StreamedResponse> _sendMultipart(
    http.MultipartRequest request, {
    String? accessToken,
    bool skipAuthLookup = false,
  }) async {
    final token = skipAuthLookup
        ? accessToken
        : accessToken ?? await _accessTokenProvider?.call();
    if (token != null) request.headers['authorization'] = 'Bearer $token';
    try {
      return await _client.send(request).timeout(_generationTimeout);
    } on TimeoutException {
      throw LandApiException(
        'Backend request timed out after ${_generationTimeout.inSeconds} seconds.',
      );
    } on http.ClientException catch (error) {
      throw LandApiException(
        'Could not connect to the backend: ${error.message}',
      );
    }
  }

  Future<http.Response> _readResponseBody(
    http.StreamedResponse response,
  ) async {
    try {
      return await http.Response.fromStream(response)
          .timeout(_generationTimeout);
    } on TimeoutException {
      throw LandApiException(
        'Backend response timed out after ${_generationTimeout.inSeconds} seconds.',
      );
    } on http.ClientException catch (error) {
      throw LandApiException(
        'Could not read the backend response: ${error.message}',
      );
    }
  }

  Map<String, dynamic> _parseObjectResponse(http.Response response) {
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _errorFromResponse(response);
    }
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) return decoded;
      throw const FormatException('Expected a JSON object.');
    } on FormatException catch (error) {
      throw LandApiException('Invalid response from backend: ${error.message}');
    }
  }

  Map<String, Object?> _geographicCoordinates(List<List<double>> coordinates) =>
      {
        'coordinates': coordinates,
        'coordinate_system': 'geographic',
        'crs': 'EPSG:4326',
      };

  Uri _resolveModelUri(String modelDownloadUrl) {
    try {
      final uri = Uri.parse(modelDownloadUrl);
      if (uri.hasScheme) {
        if (!{'http', 'https'}.contains(uri.scheme) || !uri.hasAuthority) {
          throw const FormatException('Expected an HTTP(S) URL.');
        }
        if (api_config.isLoopbackHost(uri.host) &&
            !api_config.isLoopbackHost(_baseUri.host)) {
          return Uri(
            scheme: _baseUri.scheme,
            host: _baseUri.host,
            port: _baseUri.hasPort ? _baseUri.port : null,
            path: uri.path,
            query: uri.query.isEmpty ? null : uri.query,
          );
        }
        if (uri.scheme != _baseUri.scheme ||
            uri.host != _baseUri.host ||
            uri.port != _baseUri.port) {
          throw const FormatException(
            'Model URL must use the configured backend origin.',
          );
        }
        return uri;
      }
      return _baseUri.resolveUri(uri);
    } on FormatException catch (error) {
      throw LandApiException('Invalid model download URL: ${error.message}');
    }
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

String? _optionalString(Object? value, String field) {
  if (value == null) return null;
  return _string(value, field);
}

String? _nullableString(Object? value, String field) {
  if (value == null) return null;
  if (value is String) return value;
  throw FormatException('Invalid "$field".');
}

DateTime? _optionalDateTime(Object? value, String field) {
  if (value == null) return null;
  if (value is! String) throw FormatException('Invalid "$field".');
  final parsed = DateTime.tryParse(value);
  if (parsed == null) throw FormatException('Invalid "$field".');
  return parsed;
}

int? _optionalInt(Object? value, String field) {
  if (value == null) return null;
  if (value is int) return value;
  throw FormatException('Invalid "$field".');
}

List<List<double>> _coordinateList(Object? value) {
  if (value is! List || value.length < 4) {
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

List<Map<String, dynamic>> _mapList(Object? value, String field) {
  if (value == null) return const [];
  if (value is! List) throw FormatException('Invalid "$field" in layout.');
  return value
      .map((item) {
        if (item is! Map) {
          throw FormatException('Invalid item in "$field" in layout.');
        }
        return Map<String, dynamic>.from(item);
      })
      .toList(growable: false);
}

Map<String, dynamic>? _mapValue(Object? value, String field) {
  if (value == null) return null;
  if (value is! Map) throw FormatException('Invalid "$field" in layout.');
  return Map<String, dynamic>.from(value);
}

Map<String, dynamic> _requiredMap(Object? value, String field) {
  if (value is Map) return Map<String, dynamic>.from(value);
  throw FormatException('Missing or invalid "$field".');
}
