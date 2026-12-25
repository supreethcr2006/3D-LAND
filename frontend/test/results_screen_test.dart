import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';
import 'package:landgen_3d/core/theme/app_theme.dart';
import 'package:landgen_3d/screens/results/land_results_screen.dart';

void main() {
  testWidgets(
    'edit and regenerate keeps the project and displays its new layout',
    (WidgetTester tester) async {
      tester.view.physicalSize = const Size(400, 3000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      Map<String, dynamic>? generationRequest;
      final service = LandApiService(
        client: MockClient((request) async {
          expect(request.method, 'POST');
          expect(request.url.path, '/api/v1/lands');
          generationRequest = jsonDecode(request.body) as Map<String, dynamic>;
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
              'land_id': 'land-two',
              'name': 'Layout revision test',
              'model_download_url': '/api/v1/lands/land-two/model',
              'classification': {'classifications': [], 'features': {}},
              'layout': {
                'total_plots': 2,
                'building_height': 4,
                'plots': [_plot('PLOT_001'), _plot('PLOT_002')],
              },
              'project_id': 'project-one',
              'layout_id': 'layout-two',
              'layout_version': 2,
            }),
            200,
          );
        }),
        baseUri: Uri.parse('http://127.0.0.1:8000'),
      );

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.darkTheme,
          home: LandResultsScreen(
            result: LandGenerationResult(
              area: 100,
              perimeter: 40,
              boundary: const [
                [0, 0],
                [10, 0],
                [10, 10],
                [0, 10],
                [0, 0],
              ],
              landId: 'land-one',
              name: 'Layout revision test',
              modelDownloadUrl: '/api/v1/lands/land-one/model',
              classification: const {'classifications': [], 'features': {}},
              layout: {
                'total_plots': 1,
                'building_height': 4,
                'plots': [_plot('PLOT_001')],
              },
              projectId: 'project-one',
              layoutId: 'layout-one',
              layoutVersion: 1,
            ),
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
              roadWidth: 4,
              setbackDistance: 1,
              openSpacePercentage: 10,
            ),
            apiService: service,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('PLOT_001'), findsNothing);
      await tester.tap(find.byKey(const ValueKey('edit-layout-button')));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('layout-editor')), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('regenerate-layout-button')));
      await tester.pumpAndSettle();

      expect(generationRequest?['project_id'], 'project-one');
      expect(find.text('Technical details'), findsOneWidget);
      await tester.tap(find.text('Technical details'));
      await tester.pumpAndSettle();
      expect(find.text('PLOT_002'), findsOneWidget);
    },
  );
}

Map<String, dynamic> _plot(String id) => {
  'plot_id': id,
  'width': 10,
  'length': 10,
  'area': 100,
  'perimeter': 40,
  'boundary': [
    [0, 0],
    [10, 0],
    [10, 10],
    [0, 10],
    [0, 0],
  ],
};
