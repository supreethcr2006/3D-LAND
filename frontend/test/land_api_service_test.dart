import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';

void main() {
  final baseUri = Uri.parse('http://127.0.0.1:8000');
  const coordinates = [
    [77.1, 12.9],
    [77.2, 12.9],
    [77.2, 13.0],
    [77.1, 13.0],
    [77.1, 12.9],
  ];

  test(
    'singleton-style mutation guard rejects unauthenticated persistence',
    () async {
      final service = LandApiService(
        client: MockClient(
          (_) async => fail('No persistence request expected'),
        ),
        baseUri: baseUri,
        accessTokenProvider: () async => null,
        requireAuthenticatedMutations: true,
      );

      await expectLater(
        service.createProject(name: 'No session'),
        throwsA(
          isA<LandApiException>().having(
            (error) => error.message,
            'message',
            contains('Authenticated project access is disabled'),
          ),
        ),
      );
    },
  );

  test(
    'requires a guest token before generating into a supplied project',
    () async {
      var requests = 0;
      final service = LandApiService(
        client: MockClient((_) async {
          requests++;
          return http.Response('{}', 200);
        }),
        baseUri: baseUri,
        accessTokenProvider: () async => null,
        requireAuthenticatedMutations: true,
        autoCreateProjects: false,
      );
      final requirements = const LandPlanningRequirements(
        plotWidth: 10,
        plotLength: 15,
      );

      await expectLater(
        service.createLand(
          coordinates: coordinates,
          name: 'Existing project',
          requirements: requirements,
          projectId: 'private-project',
        ),
        throwsA(isA<LandApiException>()),
      );
      await expectLater(
        service.createLandFromCsv(
          filename: 'boundary.csv',
          bytes: Uint8List.fromList(utf8.encode('longitude,latitude\n')),
          name: 'Existing project',
          requirements: requirements,
          projectId: 'private-project',
        ),
        throwsA(isA<LandApiException>()),
      );
      await expectLater(
        service.recommendLayout(
          coordinates: coordinates,
          name: 'Existing project',
          requirements: requirements,
          projectId: 'private-project',
        ),
        throwsA(isA<LandApiException>()),
      );
      await expectLater(
        service.validateLayout(
          landBoundary: const [
            [0, 0],
            [20, 0],
            [20, 10],
            [0, 10],
          ],
          layout: const {},
          projectId: 'private-project',
        ),
        throwsA(isA<LandApiException>()),
      );
      await expectLater(
        service.compareLayouts(
          landBoundary: const [
            [0, 0],
            [20, 0],
            [20, 10],
            [0, 10],
          ],
          layouts: const [],
          projectId: 'private-project',
        ),
        throwsA(isA<LandApiException>()),
      );

      expect(requests, 0);
    },
  );

  test(
    'allows generation without a project when persistence is disabled',
    () async {
      final requests = <http.Request>[];
      final service = LandApiService(
        client: MockClient((request) async {
          requests.add(request);
          expect(request.headers.containsKey('authorization'), isFalse);
          return http.Response(
            jsonEncode({
              'area': 200,
              'perimeter': 60,
              'local_coordinates': [
                [0, 0],
                [20, 0],
                [20, 10],
                [0, 10],
                [0, 0],
              ],
              'land_id': 'preview-land',
              'name': 'Preview land',
              'model_download_url': '/api/v1/lands/preview-land/model',
              'classification': {'classifications': [], 'features': {}},
              'layout': null,
            }),
            200,
          );
        }),
        baseUri: baseUri,
        accessTokenProvider: () async => null,
        requireAuthenticatedMutations: true,
        autoCreateProjects: false,
      );
      final requirements = const LandPlanningRequirements(
        plotWidth: 10,
        plotLength: 15,
      );

      final generated = await service.createLand(
        coordinates: coordinates,
        name: 'Preview land',
        requirements: requirements,
      );
      final uploaded = await service.createLandFromCsv(
        filename: 'boundary.csv',
        bytes: Uint8List.fromList(utf8.encode('longitude,latitude\n')),
        name: 'Preview land',
        requirements: requirements,
      );

      expect(generated.landId, 'preview-land');
      expect(uploaded.landId, 'preview-land');
      expect(requests.map((request) => request.url.path), [
        '/api/v1/lands',
        '/api/v1/lands/upload',
      ]);
    },
  );

  test('automatic planning omits manual plot dimensions by default', () {
    const requirements = LandPlanningRequirements();

    expect(requirements.toJson().containsKey('plot_width'), isFalse);
    expect(requirements.toJson().containsKey('plot_length'), isFalse);
    expect(requirements.toJson().containsKey('road_width'), isFalse);
    expect(requirements.toJson().containsKey('setback_distance'), isFalse);
    expect(requirements.toJson().containsKey('open_space_percentage'), isFalse);
    expect(requirements.toJson()['planning_mode'], 'automatic');
    expect(
      requirements.toJson()['optimization_objective'],
      'balanced_development',
    );
    expect(requirements.toMultipartFields()['planning_mode'], 'automatic');
  });

  test(
    'submits geographic coordinates and parses backend layout output',
    () async {
      final client = MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url, baseUri.resolve('/api/v1/lands'));
        expect(request.headers['content-type'], 'application/json');
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['coordinates'], coordinates);
        expect(body['coordinate_system'], 'geographic');
        expect(body['crs'], 'EPSG:4326');
        expect(body['plot_width'], 10.0);
        expect(body['plot_length'], 15.0);
        expect(body['road_width'], 4.0);
        expect(body['setback_distance'], 1.0);
        expect(body['open_space_percentage'], 10.0);
        expect(body['preferred_orientation'], 'auto');
        expect(body['planning_mode'], 'automatic');
        expect(body['optimization_objective'], 'balanced_development');
        expect(body['requested_plot_count'], 12);
        expect(body['land_type'], 'residential');
        expect(body['government_rule_set'], 'bengaluru_bda_declared_lpa');
        expect(body['planning_area'], 'bengaluru_bda_declared_lpa');
        return http.Response(
          jsonEncode({
            'area': 250,
            'perimeter': 65,
            'local_coordinates': [
              [0, 0],
              [20, 0],
              [20, 10],
              [0, 10],
              [0, 0],
            ],
            'land_id': 'land-abc',
            'name': 'Test Land',
            'model_download_url':
                'http://127.0.0.1:8000/api/v1/lands/land-abc/model',
            'classification': {
              'classifications': ['rectangular'],
              'explanations': {'rectangular': 'Four-sided boundary.'},
              'features': {'area': 250, 'aspect_ratio': 1.5},
            },
            'layout': {
              'total_plots': 1,
              'plots': [
                {
                  'plot_id': 'PLOT_001',
                  'width': 10,
                  'length': 15,
                  'area': 150,
                  'boundary': [
                    [0, 0],
                    [10, 0],
                    [10, 15],
                    [0, 0],
                  ],
                },
              ],
              'common_areas': [],
            },
          }),
          200,
        );
      });
      final service = LandApiService(client: client, baseUri: baseUri);

      final result = await service.createLand(
        coordinates: coordinates,
        name: 'Test Land',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 15,
          requestedPlotCount: 12,
          landType: 'residential',
          governmentRuleSet: 'bengaluru_bda_declared_lpa',
          planningArea: 'bengaluru_bda_declared_lpa',
        ),
      );

      expect(result.area, 250);
      expect(result.perimeter, 65);
      expect(result.classification['classifications'], ['rectangular']);
      expect(result.classification['features']['aspect_ratio'], 1.5);
      expect(result.totalPlots, 1);
      expect(result.plots.single['plot_id'], 'PLOT_001');
      expect(result.modelDownloadUrl, contains('/land-abc/model'));
    },
  );

  test('reports FastAPI validation details', () async {
    final service = LandApiService(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({
            'detail': [
              {'msg': 'invalid boundary'},
            ],
          }),
          422,
        ),
      ),
      baseUri: baseUri,
    );

    await expectLater(
      service.createLand(
        coordinates: const [],
        name: 'Test',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 10,
        ),
      ),
      throwsA(
        isA<LandApiException>().having(
          (error) => error.message,
          'message',
          contains('invalid boundary'),
        ),
      ),
    );
  });

  test('rejects generation responses missing land classification', () async {
    final service = LandApiService(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({
            'area': 250,
            'perimeter': 65,
            'local_coordinates': [
              [0, 0],
              [20, 0],
              [20, 10],
              [0, 10],
              [0, 0],
            ],
            'land_id': 'land-abc',
            'name': 'Test Land',
            'model_download_url':
                'http://127.0.0.1:8000/api/v1/lands/land-abc/model',
          }),
          200,
        ),
      ),
      baseUri: baseUri,
    );

    await expectLater(
      service.createLand(
        coordinates: const [],
        name: 'Test',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 10,
        ),
      ),
      throwsA(
        isA<LandApiException>().having(
          (error) => error.message,
          'message',
          contains('classification'),
        ),
      ),
    );
  });

  test('downloads only binary GLB payloads', () async {
    final validGlb = Uint8List.fromList([
      0x67,
      0x6c,
      0x54,
      0x46,
      2,
      0,
      0,
      0,
      12,
      0,
      0,
      0,
    ]);
    final service = LandApiService(
      client: MockClient((request) async {
        expect(request.url.path, '/api/v1/lands/land-abc/model');
        return http.Response.bytes(validGlb, 200);
      }),
      baseUri: baseUri,
    );

    expect(
      await service.downloadModel(
        'http://127.0.0.1:8000/api/v1/lands/land-abc/model',
      ),
      validGlb,
    );
  });

  test('rejects non-GLB model responses', () async {
    final service = LandApiService(
      client: MockClient(
        (_) async => http.Response.bytes(utf8.encode('not a model'), 200),
      ),
      baseUri: baseUri,
    );

    await expectLater(
      service.downloadModel('http://127.0.0.1:8000/model'),
      throwsA(isA<LandApiException>()),
    );
  });

  test('does not send credentials to a model URL on another origin', () async {
    final requests = <http.Request>[];
    final service = LandApiService(
      client: MockClient((request) async {
        requests.add(request);
        return http.Response.bytes(
          Uint8List.fromList([0x67, 0x6c, 0x54, 0x46, 2, 0, 0, 0, 12, 0, 0, 0]),
          200,
        );
      }),
      baseUri: baseUri,
      accessTokenProvider: () async => 'private-guest-token',
    );

    await expectLater(
      service.downloadModel('https://unexpected.example/model.glb'),
      throwsA(
        isA<LandApiException>().having(
          (error) => error.message,
          'message',
          contains('configured backend origin'),
        ),
      ),
    );

    expect(requests, isEmpty);
  });

  test('posts classification requests with geographic CRS metadata', () async {
    final service = LandApiService(
      client: MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url, baseUri.resolve('/api/v1/lands/classify'));
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['coordinates'], coordinates);
        expect(body['crs'], 'EPSG:4326');
        expect(body['small_area_max'], 3000);
        return http.Response(
          jsonEncode({
            'classifications': ['rectangular'],
            'features': {'area': 250, 'aspect_ratio': 1.5},
            'explanations': {'rectangular': 'Rectangle.'},
          }),
          200,
        );
      }),
      baseUri: baseUri,
    );

    final result = await service.classifyLand(
      coordinates: coordinates,
      smallAreaMax: 3000,
    );
    expect(result['classifications'], ['rectangular']);
  });

  test(
    'posts recommendation requests and parses the complete response',
    () async {
      final service = LandApiService(
        client: MockClient((request) async {
          expect(request.url, baseUri.resolve('/api/v1/lands/recommendations'));
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['land_id'], 'preview-normal');
          expect(body['preferred_orientation'], 'normal');
          expect(body['planning_constraints'], {'minimum_plot_area': 40});
          return http.Response(
            jsonEncode({
              'recommendation': {'orientation': 'normal'},
              'alternatives': {
                'normal': {'is_valid': true},
              },
              'layout': {'plots': []},
            }),
            200,
          );
        }),
        baseUri: baseUri,
      );

      final result = await service.recommendLayout(
        coordinates: coordinates,
        name: 'Test land',
        landId: 'preview-normal',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 15,
          preferredOrientation: 'normal',
          planningConstraints: {'minimum_plot_area': 40},
        ),
      );
      expect(result['recommendation']['orientation'], 'normal');
    },
  );

  test(
    'posts local-metre layout validation with optional constraints',
    () async {
      final service = LandApiService(
        client: MockClient((request) async {
          expect(
            request.url,
            baseUri.resolve('/api/v1/planning/validate-layout'),
          );
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['coordinate_system'], 'local_meters');
          expect(body['units'], 'meters');
          expect(body['land_boundary'], [
            [0, 0],
            [20, 0],
            [20, 10],
            [0, 10],
          ]);
          expect(body['layout']['layout_id'], 'layout-a');
          expect(body['planning_constraints'], {'minimum_plot_count': 1});
          return http.Response(
            jsonEncode({'is_valid': true, 'errors': [], 'warnings': []}),
            200,
          );
        }),
        baseUri: baseUri,
      );

      final result = await service.validateLayout(
        landBoundary: const [
          [0, 0],
          [20, 0],
          [20, 10],
          [0, 10],
        ],
        layout: const {'layout_id': 'layout-a'},
        planningConstraints: const {'minimum_plot_count': 1},
      );
      expect(result['is_valid'], isTrue);
    },
  );

  test('posts two local-metre layouts for backend comparison', () async {
    final service = LandApiService(
      client: MockClient((request) async {
        expect(request.url, baseUri.resolve('/api/v1/lands/compare-layouts'));
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['layouts'], [
          {'layout_id': 'normal'},
          {'layout_id': 'rotated'},
        ]);
        return http.Response(
          jsonEncode({
            'recommended_layout_id': 'rotated',
            'alternatives': [],
            'ranking': [],
          }),
          200,
        );
      }),
      baseUri: baseUri,
    );

    final result = await service.compareLayouts(
      landBoundary: const [
        [0, 0],
        [20, 0],
        [20, 10],
        [0, 10],
      ],
      layouts: const [
        {'layout_id': 'normal'},
        {'layout_id': 'rotated'},
      ],
    );
    expect(result['recommended_layout_id'], 'rotated');
  });

  test(
    'loads available rule sets and the selected rule-set document',
    () async {
      final service = LandApiService(
        client: MockClient((request) async {
          if (request.url.path == '/api/v1/planning/rule-sets') {
            expect(request.method, 'GET');
            return http.Response(
              jsonEncode({
                'rule_sets': ['structural', 'rule set'],
              }),
              200,
            );
          }
          expect(request.url.path, '/api/v1/planning/rule-sets/rule%20set');
          return http.Response(
            jsonEncode({'rule_set': 'rule set', 'status': 'unverified'}),
            200,
          );
        }),
        baseUri: baseUri,
      );

      expect(await service.getPlanningRuleSets(), ['structural', 'rule set']);
      expect(
        (await service.getPlanningRuleSet('rule set'))['status'],
        'unverified',
      );
    },
  );

  test('encodes planning constraints as JSON in CSV form uploads', () async {
    final service = LandApiService(
      client: MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url, baseUri.resolve('/api/v1/lands/upload'));
        expect(request.headers['accept'], 'application/json');
        expect(
          request.headers['content-type'],
          startsWith('multipart/form-data; boundary='),
        );
        final body = request.body;
        expect(body, contains('name="planning_constraints"'));
        expect(body, contains('{"minimum_plot_area":40}'));
        expect(body, contains('name="plot_width"'));
        expect(body, contains('10.0'));
        expect(body, contains('filename="boundary.csv"'));
        return http.Response(
          jsonEncode({
            'area': 200,
            'perimeter': 60,
            'local_coordinates': [
              [0, 0],
              [20, 0],
              [20, 10],
              [0, 10],
              [0, 0],
            ],
            'land_id': 'csv-lot',
            'name': 'CSV lot',
            'model_download_url': '/api/v1/lands/csv-lot/model',
            'classification': {'classifications': [], 'features': {}},
            'layout': null,
          }),
          200,
        );
      }),
      baseUri: baseUri,
    );

    final result = await service.createLandFromCsv(
      filename: 'boundary.csv',
      bytes: Uint8List.fromList(utf8.encode('longitude,latitude\n')),
      name: 'CSV lot',
      requirements: const LandPlanningRequirements(
        plotWidth: 10,
        plotLength: 15,
        planningConstraints: {'minimum_plot_area': 40},
      ),
    );
    expect(result.landId, 'csv-lot');
  });

  test('resolves relative model URLs against the configured backend', () async {
    final service = LandApiService(
      client: MockClient((request) async {
        expect(request.url, baseUri.resolve('/api/v1/lands/land-abc/model'));
        return http.Response.bytes(
          Uint8List.fromList([0x67, 0x6c, 0x54, 0x46, 2, 0, 0, 0, 12, 0, 0, 0]),
          200,
        );
      }),
      baseUri: baseUri,
    );

    await service.downloadModel('/api/v1/lands/land-abc/model');
  });

  test('rejects malformed nested layout collections immediately', () async {
    final service = LandApiService(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({
            'area': 200,
            'perimeter': 60,
            'local_coordinates': [
              [0, 0],
              [20, 0],
              [20, 10],
              [0, 10],
            ],
            'land_id': 'land-abc',
            'name': 'Test land',
            'model_download_url': '/api/v1/lands/land-abc/model',
            'classification': {'classifications': []},
            'layout': {
              'plots': [null],
            },
          }),
          200,
        ),
      ),
      baseUri: baseUri,
    );

    await expectLater(
      service.createLand(
        coordinates: coordinates,
        name: 'Test land',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 15,
        ),
      ),
      throwsA(isA<LandApiException>()),
    );
  });

  test('reports request timeouts as actionable API exceptions', () async {
    final service = LandApiService(
      client: MockClient((_) => Completer<http.Response>().future),
      baseUri: baseUri,
      requestTimeout: const Duration(milliseconds: 1),
    );

    await expectLater(
      service.classifyLand(coordinates: coordinates),
      throwsA(
        isA<LandApiException>().having(
          (error) => error.message,
          'message',
          contains('timed out'),
        ),
      ),
    );
  });
}
