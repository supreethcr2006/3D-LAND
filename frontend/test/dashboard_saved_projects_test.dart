import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';
import 'package:landgen_3d/screens/dashboard/dashboard_screen.dart';

void main() {
  const project = {
    'id': 'project-1',
    'name': 'Riverside Layout',
    'status': 'active',
    'description': null,
    'location': 'Mysuru',
    'intended_land_use': 'residential',
  };
  final backendUri = Uri.parse('http://127.0.0.1:8000');

  LandApiService serviceFor(
    Future<http.Response> Function(http.Request) handler,
  ) => LandApiService(
    client: MockClient((request) async {
      expect(request.headers['authorization'], 'Bearer dashboard-user');
      return handler(request);
    }),
    baseUri: backendUri,
    accessTokenProvider: () async => 'dashboard-user',
  );

  testWidgets('shows loading and then saved project metadata', (tester) async {
    final response = Completer<http.Response>();
    final service = serviceFor((request) => response.future);
    await tester.pumpWidget(
      MaterialApp(home: DashboardScreen(service: service)),
    );

    await tester.pump();
    expect(find.text('Loading saved projects...'), findsOneWidget);

    response.complete(
      http.Response(
        jsonEncode({
          'projects': [project],
          'page': 1,
          'page_size': 20,
        }),
        200,
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Riverside Layout'), findsOneWidget);
    expect(find.text('active'), findsOneWidget);
    expect(find.text('residential • Mysuru'), findsOneWidget);
    expect(find.text('Open'), findsOneWidget);
    expect(find.text('GLB'), findsOneWidget);
    expect(find.text('JSON'), findsOneWidget);
  });

  testWidgets('opens and restores the latest completed saved layout', (
    tester,
  ) async {
    final requests = <String>[];
    final savedLayout = {
      'area': 250,
      'perimeter': 65,
      'local_coordinates': [
        [0, 0],
        [20, 0],
        [20, 10],
        [0, 10],
        [0, 0],
      ],
      'land_id': 'saved-land',
      'name': 'Riverside Layout',
      'model_download_url': '/api/v1/projects/project-1/layouts/layout-1/model',
      'classification': {'classifications': [], 'features': {}},
      'layout': {'plots': [], 'total_plots': 0},
      'project_id': 'project-1',
      'layout_id': 'layout-1',
      'layout_version': 3,
    };
    final service = serviceFor((request) async {
      requests.add(request.url.path);
      if (request.url.path == '/api/v1/projects') {
        return http.Response(
          jsonEncode({
            'projects': [project],
            'page': 1,
            'page_size': 20,
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/projects/project-1') {
        return http.Response(
          jsonEncode({
            'boundary': {
              'original_coordinates': [
                [77, 12],
                [77.001, 12],
                [77.001, 12.001],
                [77, 12.001],
                [77, 12],
              ],
            },
            'planning_preferences': {
              'plot_width': 10,
              'plot_length': 10,
              'road_width': 4,
              'setback_distance': 1,
              'open_space_percentage': 10,
              'preferred_orientation': 'normal',
            },
            'latest_layout': {
              'id': 'layout-1',
              'version': 3,
              'status': 'completed',
            },
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/projects/project-1/layouts/layout-1') {
        return http.Response(jsonEncode(savedLayout), 200);
      }
      if (request.url.path ==
          '/api/v1/projects/project-1/layouts/layout-1/model') {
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
      throw StateError('Unexpected request: ${request.url.path}');
    });
    await tester.pumpWidget(
      MaterialApp(
        home: DashboardScreen(
          service: service,
          modelViewerBuilder: (_) => const SizedBox(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final openButton = find.text('Open');
    await tester.ensureVisible(openButton);
    await tester.tap(openButton);
    for (var index = 0; index < 5; index++) {
      await tester.pump(const Duration(milliseconds: 100));
    }

    expect(find.text('Generated 3D layout'), findsOneWidget);
    expect(find.text('250.00 m²'), findsOneWidget);
    expect(requests, contains('/api/v1/projects/project-1/layouts/layout-1'));
  });

  testWidgets('shows empty and retryable project-list error states', (
    tester,
  ) async {
    var requestCount = 0;
    final service = serviceFor((_) async {
      requestCount++;
      if (requestCount == 1) {
        return http.Response(
          jsonEncode({'detail': 'Project service unavailable.'}),
          503,
        );
      }
      return http.Response(
        jsonEncode({'projects': [], 'page': 1, 'page_size': 20}),
        200,
      );
    });
    await tester.pumpWidget(
      MaterialApp(home: DashboardScreen(service: service)),
    );
    await tester.pumpAndSettle();

    expect(find.text('Could not load saved projects.'), findsOneWidget);
    final retryButton = find.text('Retry');
    await tester.ensureVisible(retryButton);
    await tester.tap(retryButton);
    await tester.pumpAndSettle();

    expect(find.text('No projects yet'), findsOneWidget);
    expect(requestCount, 2);
  });

  testWidgets('downloads the latest saved GLB and layout JSON', (tester) async {
    final savedFiles = <String, List<int>>{};
    final layoutJson = {
      'area': 250,
      'perimeter': 65,
      'local_coordinates': [
        [0, 0],
        [20, 0],
        [20, 10],
        [0, 10],
        [0, 0],
      ],
      'land_id': 'saved-land',
      'name': 'Riverside Layout',
      'model_download_url': '/api/v1/projects/project-1/layouts/layout-1/model',
      'classification': {'classifications': [], 'features': {}},
      'layout': {'plots': []},
      'project_id': 'project-1',
      'layout_id': 'layout-1',
      'layout_version': 3,
    };
    final service = serviceFor((request) async {
      if (request.url.path == '/api/v1/projects') {
        return http.Response(
          jsonEncode({
            'projects': [project],
            'page': 1,
            'page_size': 20,
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/projects/project-1') {
        return http.Response(
          jsonEncode({
            'latest_layout': {
              'id': 'layout-1',
              'version': 3,
              'status': 'completed',
            },
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/projects/project-1/assets') {
        return http.Response(
          jsonEncode({
            'assets': [
              {
                'id': 'asset-glb',
                'layout_id': 'layout-1',
                'file_type': 'glb',
                'file_name': 'riverside.glb',
                'file_size': 12,
                'content_type': 'model/gltf-binary',
              },
            ],
          }),
          200,
        );
      }
      if (request.url.path ==
          '/api/v1/projects/project-1/assets/asset-glb/download') {
        return http.Response.bytes([0x67, 0x6c, 0x54, 0x46], 200);
      }
      if (request.url.path == '/api/v1/projects/project-1/layouts/layout-1') {
        return http.Response(jsonEncode(layoutJson), 200);
      }
      throw StateError('Unexpected request: ${request.url.path}');
    });
    await tester.pumpWidget(
      MaterialApp(
        home: DashboardScreen(
          service: service,
          saveFile: (name, bytes) async {
            savedFiles[name] = bytes;
            return name;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();

    final glbButton = find.text('GLB');
    await tester.ensureVisible(glbButton);
    await tester.tap(glbButton);
    await tester.pumpAndSettle();
    expect(savedFiles['riverside.glb'], [0x67, 0x6c, 0x54, 0x46]);

    final jsonButton = find.text('JSON');
    await tester.ensureVisible(jsonButton);
    await tester.tap(jsonButton);
    await tester.pumpAndSettle();
    final jsonFile = savedFiles['Riverside_Layout-v3.json'];
    expect(jsonFile, isNotNull);
    expect(jsonDecode(utf8.decode(jsonFile!)), layoutJson);
  });
}
