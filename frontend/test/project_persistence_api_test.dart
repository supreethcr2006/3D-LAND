import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/auth_session_service.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';
import 'package:landgen_3d/core/theme/app_theme.dart';
import 'package:landgen_3d/screens/projects/project_details_screen.dart';

void main() {
  final backendUri = Uri.parse('http://127.0.0.1:8000');

  test(
    'creates a project with guest auth before persisting a generated layout',
    () async {
      final requests = <http.Request>[];
      final service = LandApiService(
        client: MockClient((request) async {
          requests.add(request);
          expect(request.headers['authorization'], 'Bearer guest-token');
          if (request.url.path == '/api/v1/projects') {
            expect(request.method, 'POST');
            expect(jsonDecode(request.body), {'name': 'Farm layout'});
            return http.Response(
              jsonEncode({
                'id': 'project-1',
                'name': 'Farm layout',
                'status': 'draft',
                'description': null,
                'location': null,
                'intended_land_use': null,
                'input_method': null,
                'selected_layout_id': null,
                'created_at': '2026-12-22T00:00:00Z',
                'updated_at': '2026-12-22T00:00:00Z',
              }),
              201,
            );
          }
          expect(request.url.path, '/api/v1/lands');
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['project_id'], 'project-1');
          expect(body['input_method'], 'map');
          return http.Response(
            jsonEncode({
              'area': 250,
              'perimeter': 65,
              'bounding_box': [0, 0, 20, 10],
              'coordinate_system': 'local_meters',
              'units': 'meters',
              'local_coordinates': [
                [0, 0],
                [20, 0],
                [20, 10],
                [0, 10],
                [0, 0],
              ],
              'boundary': [
                [0, 0],
                [20, 0],
                [20, 10],
                [0, 10],
                [0, 0],
              ],
              'land_id': 'land-1',
              'name': 'Farm layout',
              'model_download_url': '/api/v1/lands/land-1/model',
              'classification': {'classifications': [], 'features': {}},
              'layout': {'plots': []},
              'project_id': 'project-1',
              'layout_id': 'layout-1',
              'layout_version': 1,
            }),
            200,
          );
        }),
        baseUri: backendUri,
        accessTokenProvider: () async => 'guest-token',
        autoCreateProjects: true,
      );

      final result = await service.createLand(
        coordinates: const [
          [77, 12],
          [77.001, 12],
          [77.001, 12.001],
          [77, 12.001],
          [77, 12],
        ],
        name: 'Farm layout',
        inputMethod: 'map',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 10,
        ),
      );

      expect(requests, hasLength(2));
      expect(result.projectId, 'project-1');
      expect(result.layoutId, 'layout-1');
      expect(result.layoutVersion, 1);
    },
  );

  test(
    'allows non-persistent boundary generation when guest auth is unavailable',
    () async {
      var requests = 0;
      final service = LandApiService(
        client: MockClient((request) async {
          requests++;
          expect(request.url.path, '/api/v1/lands');
          expect(request.headers.containsKey('authorization'), isFalse);
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body.containsKey('project_id'), isFalse);
          return generationResponse(landId: 'land-preview', name: 'Preview');
        }),
        baseUri: backendUri,
        accessTokenProvider: () async {
          throw const LandAuthException('Anonymous sign-in unavailable');
        },
        autoCreateProjects: true,
        requireAuthenticatedMutations: true,
      );

      final result = await service.createLand(
        coordinates: const [
          [77, 12],
          [77.001, 12],
          [77.001, 12.001],
          [77, 12.001],
          [77, 12],
        ],
        name: 'Preview',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 10,
        ),
      );

      expect(requests, 1);
      expect(result.projectId, isNull);
    },
  );

  test(
    'keeps project-scoped generation blocked when guest auth is unavailable',
    () async {
      var requests = 0;
      final service = LandApiService(
        client: MockClient((_) async {
          requests++;
          return generationResponse(landId: 'land', name: 'Saved');
        }),
        baseUri: backendUri,
        accessTokenProvider: () async {
          throw const LandAuthException('Anonymous sign-in unavailable');
        },
        autoCreateProjects: true,
        requireAuthenticatedMutations: true,
      );

      await expectLater(
        service.createLand(
          coordinates: const [
            [77, 12],
            [77.001, 12],
            [77.001, 12.001],
            [77, 12.001],
            [77, 12],
          ],
          name: 'Saved',
          projectId: 'existing-project',
          requirements: const LandPlanningRequirements(
            plotWidth: 10,
            plotLength: 10,
          ),
        ),
        throwsA(isA<LandAuthException>()),
      );

      expect(requests, 0);
    },
  );

  test(
    'allows non-persistent CSV generation when guest auth is unavailable',
    () async {
      var requests = 0;
      final service = LandApiService(
        client: MockClient((request) async {
          requests++;
          expect(request.url.path, '/api/v1/lands/upload');
          expect(request.headers.containsKey('authorization'), isFalse);
          return generationResponse(landId: 'csv-preview', name: 'CSV preview');
        }),
        baseUri: backendUri,
        accessTokenProvider: () async {
          throw const LandAuthException('Anonymous sign-in unavailable');
        },
        autoCreateProjects: true,
        requireAuthenticatedMutations: true,
      );

      final result = await service.createLandFromCsv(
        filename: 'boundary.csv',
        bytes: Uint8List(0),
        name: 'CSV preview',
        requirements: const LandPlanningRequirements(
          plotWidth: 10,
          plotLength: 10,
        ),
      );

      expect(requests, 1);
      expect(result.projectId, isNull);
    },
  );

  test(
    'lists and deletes only through authenticated project endpoints',
    () async {
      var deleteCalled = false;
      final service = LandApiService(
        client: MockClient((request) async {
          expect(request.headers['authorization'], 'Bearer saved-guest');
          if (request.method == 'GET') {
            expect(request.url.path, '/api/v1/projects');
            return http.Response(
              jsonEncode({
                'projects': [
                  {
                    'id': 'project-2',
                    'name': 'Saved layout',
                    'status': 'active',
                    'description': null,
                    'location': null,
                    'intended_land_use': 'residential',
                  },
                ],
                'page': 1,
                'page_size': 20,
              }),
              200,
            );
          }

          expect(request.method, 'DELETE');
          expect(request.url.path, '/api/v1/projects/project-2');
          deleteCalled = true;
          return http.Response('', 204);
        }),
        baseUri: backendUri,
        accessTokenProvider: () async => 'saved-guest',
      );

      final projects = await service.listProjects();
      expect(projects.single.id, 'project-2');
      await service.deleteProject('project-2');
      expect(deleteCalled, isTrue);
    },
  );

  test(
    'lists and downloads saved project assets through authenticated endpoints',
    () async {
      final requests = <http.Request>[];
      final service = LandApiService(
        client: MockClient((request) async {
          requests.add(request);
          expect(request.headers['authorization'], 'Bearer saved-guest');
          if (request.url.path == '/api/v1/projects/project-3/assets') {
            return http.Response(
              jsonEncode({
                'assets': [
                  {
                    'id': 'asset-1',
                    'layout_id': 'layout-1',
                    'file_type': 'survey_csv',
                    'file_name': 'survey.csv',
                    'file_size': 12,
                    'content_type': 'text/csv',
                  },
                ],
              }),
              200,
            );
          }

          expect(
            request.url.path,
            '/api/v1/projects/project-3/assets/asset-1/download',
          );
          return http.Response.bytes([1, 2, 3], 200);
        }),
        baseUri: backendUri,
        accessTokenProvider: () async => 'saved-guest',
      );

      final assets = await service.listProjectAssets('project-3');
      final bytes = await service.downloadProjectAsset('project-3', 'asset-1');

      expect(assets.single.fileType, 'survey_csv');
      expect(assets.single.fileName, 'survey.csv');
      expect(bytes, [1, 2, 3]);
      expect(requests, hasLength(2));
    },
  );

  testWidgets(
    'project details opens the selected saved layout with stored preferences',
    (tester) async {
      final service = LandApiService(
        client: MockClient((request) async {
          expect(request.headers['authorization'], 'Bearer saved-guest');
          if (request.url.path == '/api/v1/projects/project-4') {
            return http.Response(
              jsonEncode({
                'project': {
                  'id': 'project-4',
                  'name': 'Saved layout',
                  'status': 'active',
                  'selected_layout_id': 'layout-4',
                },
                'boundary': {
                  'local_coordinates': [
                    [0, 0],
                    [20, 0],
                    [20, 10],
                    [0, 10],
                    [0, 0],
                  ],
                },
                'analysis': {},
                'planning_preferences': {
                  'plot_width': 10,
                  'plot_length': 12,
                  'road_width': 4,
                  'setback_distance': 1,
                  'open_space_percentage': 10,
                  'preferred_orientation': 'normal',
                  'planning_mode': 'professional',
                  'optimization_objective': 'green_development',
                  'requested_plot_count': 4,
                  'minimum_plot_count': 2,
                  'maximum_plot_count': 6,
                  'min_plot_area': 80,
                  'max_plot_area': 150,
                },
                'latest_layout': {
                  'id': 'layout-4',
                  'status': 'completed',
                  'version': 3,
                },
              }),
              200,
            );
          }
          if (request.url.path == '/api/v1/projects/project-4/assets') {
            return http.Response(jsonEncode({'assets': []}), 200);
          }
          if (request.url.path ==
              '/api/v1/projects/project-4/layouts/layout-4') {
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
                'land_id': 'land-4',
                'name': 'Saved layout',
                'model_download_url':
                    '/api/v1/projects/project-4/layouts/layout-4/model',
                'classification': {'shape': 'rectangular'},
                'layout': {
                  'total_plots': 4,
                  'plots': [
                    {
                      'plot_id': 'PLOT_001',
                      'width': 10,
                      'length': 12,
                      'area': 120,
                      'perimeter': 44,
                      'boundary': [
                        [0, 0],
                        [10, 0],
                        [10, 12],
                        [0, 12],
                        [0, 0],
                      ],
                    },
                  ],
                },
                'project_id': 'project-4',
                'layout_id': 'layout-4',
                'layout_version': 3,
              }),
              200,
            );
          }
          return http.Response('not found', 404);
        }),
        baseUri: backendUri,
        accessTokenProvider: () async => 'saved-guest',
      );

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.darkTheme,
          home: ProjectDetailsScreen(
            project: const LandProject(
              id: 'project-4',
              name: 'Saved layout',
              status: 'active',
            ),
            apiService: service,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(
        find.byKey(const ValueKey('open-saved-layout-button')),
        findsOneWidget,
      );
      await tester.ensureVisible(
        find.byKey(const ValueKey('open-saved-layout-button')),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('open-saved-layout-button')));
      await tester.pumpAndSettle();

      expect(
        find.byKey(const ValueKey('vinyasa-studio-results')),
        findsOneWidget,
      );
    },
  );

  test(
    'selects a saved layout through the authenticated project endpoint',
    () async {
      final service = LandApiService(
        client: MockClient((request) async {
          expect(request.method, 'PATCH');
          expect(
            request.url.path,
            '/api/v1/projects/project-4/layouts/layout-4/select',
          );
          expect(request.headers['authorization'], 'Bearer saved-guest');
          return http.Response(
            jsonEncode({'selected_layout_id': 'layout-4'}),
            200,
          );
        }),
        baseUri: backendUri,
        accessTokenProvider: () async => 'saved-guest',
        requireAuthenticatedMutations: true,
      );

      await service.selectProjectLayout(
        projectId: 'project-4',
        layoutId: 'layout-4',
      );
    },
  );
}

http.Response generationResponse({
  required String landId,
  required String name,
}) => http.Response(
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
    'land_id': landId,
    'name': name,
    'model_download_url': '/api/v1/lands/$landId/model',
    'classification': {'classifications': [], 'features': {}},
    'layout': null,
  }),
  200,
);
