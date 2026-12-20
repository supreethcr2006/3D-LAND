import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';

void main() {
  final baseUri = Uri.parse('http://127.0.0.1:8000');

  test(
    'submits geographic coordinates and parses backend layout output',
    () async {
      final client = MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url, baseUri.resolve('/api/v1/lands'));
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['coordinates'], [
          [77.1, 12.9],
          [77.2, 12.9],
          [77.1, 12.9],
        ]);
        expect(body['plot_width'], 10.0);
        expect(body['plot_length'], 15.0);
        expect(body['road_width'], 4.0);
        expect(body['setback_distance'], 1.0);
        expect(body['open_space_percentage'], 10.0);
        expect(body['preferred_orientation'], 'auto');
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
        coordinates: const [
          [77.1, 12.9],
          [77.2, 12.9],
          [77.1, 12.9],
        ],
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
}
