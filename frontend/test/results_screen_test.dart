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
      tester.view.physicalSize = const Size(1200, 3000);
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
      await tester.tap(find.text('Planning').last);
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const ValueKey('planning-requested-plot-count')),
        '2',
      );
      await tester.enterText(
        find.byKey(const ValueKey('planning-minimum-plot-area')),
        '80',
      );
      await tester.enterText(
        find.byKey(const ValueKey('planning-maximum-plot-area')),
        '150',
      );
      await tester.tap(find.byKey(const ValueKey('planning-objective-field')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Maximum utilization').last);
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('regenerate-layout-button')));
      await tester.pumpAndSettle();

      expect(generationRequest?['project_id'], 'project-one');
      expect(
        generationRequest?['optimization_objective'],
        'maximum_utilization',
      );
      expect(generationRequest?['requested_plot_count'], 2);
      expect(generationRequest?['min_plot_area'], 80);
      expect(generationRequest?['max_plot_area'], 150);
      await tester.tap(find.text('2D Masterplan').last);
      await tester.pumpAndSettle();
      expect(find.text('Technical details'), findsOneWidget);
      await tester.tap(find.text('Technical details'));
      await tester.pumpAndSettle();
      expect(find.text('PLOT_002'), findsOneWidget);
    },
  );

  testWidgets('approved intelligence and planning screens render real state', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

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
            name: 'Screen verification',
            modelDownloadUrl: '',
            classification: const {'shape': 'rectangular'},
            layout: {
              'total_plots': 1,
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
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Intelligence').last);
    await tester.pumpAndSettle();
    expect(find.text('VINYASA Intelligence'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('intelligence-ready-state')),
      findsOneWidget,
    );
    expect(
      find.byKey(const ValueKey('fetch-intelligence-button')),
      findsOneWidget,
    );

    expect(
      find.byKey(const ValueKey('intelligence-2d-preview')),
      findsOneWidget,
    );
    await tester.tap(find.text('3D preview'));
    await tester.pump(const Duration(milliseconds: 500));
    expect(
      find.byKey(const ValueKey('intelligence-3d-preview')),
      findsOneWidget,
    );
    expect(find.byKey(const ValueKey('intelligence-2d-preview')), findsNothing);
    await tester.tap(find.text('2D plans'));
    await tester.pumpAndSettle();
    expect(
      find.byKey(const ValueKey('intelligence-2d-preview')),
      findsOneWidget,
    );

    await tester.tap(find.text('Planning').last);
    await tester.pumpAndSettle();
    expect(find.text('Configure your layout'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('planning-mode-selector')),
      findsOneWidget,
    );
    expect(
      find.byKey(const ValueKey('planning-layout-preview')),
      findsOneWidget,
    );
    expect(find.text('Generate layout'), findsOneWidget);
    expect(find.byKey(const ValueKey('edit-layout-button')), findsNothing);

    await tester.tap(find.text('2D Masterplan').last);
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('edit-layout-button')), findsOneWidget);
    expect(find.text('Technical details'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Technical details'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('Technical details'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Validate and compare layouts'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Validate and compare layouts'), findsOneWidget);

    tester.view.physicalSize = const Size(390, 844);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Intelligence').last);
    await tester.pumpAndSettle();
    expect(find.text('VINYASA Intelligence'), findsOneWidget);
    await tester.ensureVisible(find.text('Planning').last);
    await tester.tap(find.text('Planning').last);
    await tester.pumpAndSettle();
    expect(find.text('Configure your layout'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('intelligence compares and labels all backend layouts', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    List<String>? comparedLayoutIds;
    final requestedRoadNetworks = <String>[];
    Map<String, dynamic>? generationRequest;
    final service = LandApiService(
      client: MockClient((request) async {
        switch (request.url.path) {
          case '/api/v1/lands':
            generationRequest =
                jsonDecode(request.body) as Map<String, dynamic>;
            return http.Response(
              jsonEncode({
                'area': 100,
                'perimeter': 40,
                'local_coordinates': [
                  [0, 0],
                  [10, 0],
                  [10, 10],
                  [0, 10],
                  [0, 0],
                ],
                'land_id': 'land-two',
                'name': 'Comparison test',
                'model_download_url': '/api/v1/lands/land-two/model',
                'classification': {'classifications': [], 'features': {}},
                'layout': {
                  'total_plots': 1,
                  'selected_orientation': 'rotated',
                  'plots': [_plot('PLOT_UPDATED')],
                },
                'project_id': 'project-one',
                'layout_id': 'layout-two',
                'layout_version': 2,
              }),
              200,
            );
          case '/api/v1/lands/classify':
            return http.Response(jsonEncode({'classifications': []}), 200);
          case '/api/v1/planning/validate-layout':
            return http.Response(jsonEncode({'valid': true}), 200);
          case '/api/v1/lands/recommendations':
            final body = jsonDecode(request.body) as Map<String, dynamic>;
            final roadNetworkPreference =
                body['road_network_preference']?.toString() ?? 'auto';
            requestedRoadNetworks.add(roadNetworkPreference);
            if (body['planning_mode'] == 'professional' &&
                roadNetworkPreference == 'loop') {
              return http.Response(
                jsonEncode({'detail': 'Loop is infeasible for this parcel.'}),
                422,
              );
            }
            final preferredOrientation = body['preferred_orientation'];
            final orientation = preferredOrientation == 'auto'
                ? 'normal'
                : preferredOrientation as String;
            return http.Response(
              jsonEncode({
                'layout': {
                  'total_plots': 1,
                  'preferred_orientation': preferredOrientation,
                  'selected_orientation': orientation,
                  'road_network': {
                    'preference': roadNetworkPreference,
                    'configuration': roadNetworkPreference == 'auto'
                        ? 'spine'
                        : roadNetworkPreference,
                    'segments': [],
                  },
                  'plots': [_plot('PLOT_$orientation')],
                },
              }),
              200,
            );
          case '/api/v1/lands/compare-layouts':
            final body = jsonDecode(request.body) as Map<String, dynamic>;
            comparedLayoutIds = (body['layouts'] as List)
                .cast<Map<String, dynamic>>()
                .map((layout) => layout['layout_id'] as String)
                .toList();
            return http.Response(
              jsonEncode({
                'recommended_layout_id': 'alternative-auto',
                'recommendation_reasons': ['Balanced backend score.'],
              }),
              200,
            );
          default:
            throw StateError('Unexpected request: ${request.url.path}');
        }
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
            name: 'Comparison test',
            modelDownloadUrl: '',
            classification: const {'classifications': [], 'features': {}},
            layout: {
              'total_plots': 1,
              'selected_orientation': 'normal',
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
            planningMode: 'professional',
          ),
          apiService: service,
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Compare').last);
    await tester.pumpAndSettle();
    expect(find.text('Layout Comparison'), findsNWidgets(2));
    await tester.tap(find.byKey(const ValueKey('fetch-intelligence-button')));
    await tester.pumpAndSettle();

    expect(comparedLayoutIds, [
      'layout-one',
      'alternative-auto',
      'network-adaptive-1',
      'network-grid-3',
      'network-branching-4',
    ]);
    expect(
      requestedRoadNetworks,
      containsAll(['adaptive', 'spine', 'grid', 'branching', 'loop']),
    );
    expect(find.byKey(const ValueKey('intelligence-layout-0')), findsOneWidget);
    expect(
      find.text('Recommended: Plan B · Automatic orientation'),
      findsOneWidget,
    );
    expect(
      find.textContaining('Topology alternative unavailable: loop'),
      findsOneWidget,
    );
    await tester.drag(
      find.byKey(const ValueKey('intelligence-2d-preview')),
      const Offset(-1000, 0),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('intelligence-layout-3')), findsOneWidget);
    expect(
      find.text('grid network · 0 connected road segments'),
      findsOneWidget,
    );
    await tester.ensureVisible(find.byKey(const ValueKey('select-layout-3')));
    await tester.tap(find.byKey(const ValueKey('select-layout-3')));
    await tester.pumpAndSettle();
    expect(
      find.text('Selected: Plan D · Automatic orientation'),
      findsOneWidget,
    );
    await tester.ensureVisible(
      find.byKey(const ValueKey('apply-selected-layout-button')),
    );
    await tester.tap(
      find.byKey(const ValueKey('apply-selected-layout-button')),
    );
    await tester.pumpAndSettle();

    expect(generationRequest?['project_id'], 'project-one');
    expect(generationRequest?['preferred_orientation'], 'normal');
    expect(generationRequest?['road_network_preference'], 'grid');
    expect(
      find.text('Selected layout saved and 2D/3D views refreshed.'),
      findsOneWidget,
    );
    expect(find.text('Layout Comparison'), findsNothing);
  });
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
