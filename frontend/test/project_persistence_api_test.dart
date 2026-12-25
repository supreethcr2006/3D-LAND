import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';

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

  test(
    'restores saved layout data and downloads its JSON through owner routes',
    () async {
      final requests = <http.Request>[];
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
        'name': 'Saved layout',
        'model_download_url':
            '/api/v1/projects/project-4/layouts/layout-4/model',
        'classification': {'classifications': [], 'features': {}},
        'layout': {
          'plots': [
            {'plot_id': 'plot-1'},
          ],
        },
        'project_id': 'project-4',
        'layout_id': 'layout-4',
        'layout_version': 2,
      };
      final service = LandApiService(
        client: MockClient((request) async {
          requests.add(request);
          expect(request.headers['authorization'], 'Bearer saved-owner');
          expect(
            request.url.path,
            '/api/v1/projects/project-4/layouts/layout-4',
          );
          return http.Response(jsonEncode(savedLayout), 200);
        }),
        baseUri: backendUri,
        accessTokenProvider: () async => 'saved-owner',
      );

      final result = await service.getProjectLayout('project-4', 'layout-4');
      final jsonBytes = await service.downloadProjectLayoutJson(
        'project-4',
        'layout-4',
      );

      expect(result.projectId, 'project-4');
      expect(result.layoutId, 'layout-4');
      expect(result.layoutVersion, 2);
      expect(result.plots.single['plot_id'], 'plot-1');
      expect(jsonDecode(utf8.decode(jsonBytes)), savedLayout);
      expect(requests, hasLength(2));
    },
  );

  test(
    'saved layout JSON download reports missing-layout errors',
    () async {
      final service = LandApiService(
        client: MockClient(
          (_) async => http.Response(
            jsonEncode({'detail': 'Saved layout not found.'}),
            404,
          ),
        ),
        baseUri: backendUri,
        accessTokenProvider: () async => 'saved-owner',
      );

      await expectLater(
        service.downloadProjectLayoutJson('project-4', 'missing-layout'),
        throwsA(
          isA<LandApiException>().having(
            (error) => error.message,
            'message',
            contains('Saved layout not found'),
          ),
        ),
      );
    },
  );
}
