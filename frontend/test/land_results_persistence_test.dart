import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';
import 'package:landgen_3d/screens/results/land_results_screen.dart';

void main() {
  testWidgets('regeneration keeps the saved project ID', (tester) async {
    final requests = <http.Request>[];
    final backendUri = Uri.parse('http://127.0.0.1:8000');
    final service = LandApiService(
      client: MockClient((request) async {
        requests.add(request);
        expect(request.headers['authorization'], 'Bearer saved-owner');
        if (request.url.path.endsWith('/model')) {
          return http.Response.bytes([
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
          ], 200);
        }
        expect(request.url.path, '/api/v1/lands');
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['project_id'], 'project-1');
        expect(body['coordinates'], [
          [77, 12],
          [77.001, 12],
          [77.001, 12.001],
          [77, 12.001],
          [77, 12],
        ]);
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
            'land_id': 'regenerated-land',
            'name': 'Riverside Layout',
            'model_download_url':
                '/api/v1/projects/project-1/layouts/layout-2/model',
            'classification': {'classifications': [], 'features': {}},
            'layout': {'plots': [], 'total_plots': 0},
            'project_id': 'project-1',
            'layout_id': 'layout-2',
            'layout_version': 4,
          }),
          200,
        );
      }),
      baseUri: backendUri,
      accessTokenProvider: () async => 'saved-owner',
    );
    final result = LandGenerationResult(
      area: 250,
      perimeter: 65,
      boundary: const [
        [0, 0],
        [20, 0],
        [20, 10],
        [0, 10],
        [0, 0],
      ],
      landId: 'saved-land',
      name: 'Riverside Layout',
      modelDownloadUrl: '/api/v1/projects/project-1/layouts/layout-1/model',
      classification: const {'classifications': [], 'features': {}},
      layout: const {'plots': [], 'total_plots': 0},
      projectId: 'project-1',
      layoutId: 'layout-1',
      layoutVersion: 3,
    );
    await tester.pumpWidget(
      MaterialApp(
        home: LandResultsScreen(
          result: result,
          coordinates: const [
            [77, 12],
            [77.001, 12],
            [77.001, 12.001],
            [77, 12.001],
            [77, 12],
          ],
          requirements: const LandPlanningRequirements(
            plotWidth: 10,
            plotLength: 10,
            preferredOrientation: 'normal',
          ),
          service: service,
          modelViewerBuilder: (_) => const SizedBox(),
        ),
      ),
    );
    for (var index = 0; index < 5; index++) {
      await tester.pump(const Duration(milliseconds: 100));
    }

    final regenerate = find.widgetWithText(ElevatedButton, 'Regenerate layout');
    await tester.scrollUntilVisible(
      regenerate,
      300,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(regenerate);
    for (var index = 0; index < 5; index++) {
      await tester.pump(const Duration(milliseconds: 100));
    }

    expect(
      requests.any((request) => request.url.path == '/api/v1/lands'),
      isTrue,
    );
    expect(
      requests.where((request) => request.url.path == '/api/v1/lands'),
      hasLength(1),
    );
  });
}
