import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:landgen_3d/main.dart';
import 'package:landgen_3d/core/constants/app_constants.dart';
import 'package:landgen_3d/core/network/auth_session_service.dart';
import 'package:landgen_3d/core/network/auth_startup_controller.dart';
import 'package:landgen_3d/core/theme/app_theme.dart';
import 'package:landgen_3d/core/theme/vinyasa_components.dart';
import 'package:landgen_3d/screens/csv_upload/csv_upload_screen.dart';
import 'package:landgen_3d/screens/create_project/create_project_screen.dart';
import 'package:landgen_3d/screens/splash/splash_screen.dart';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:landgen_3d/core/network/land_api_service.dart';
import 'package:landgen_3d/screens/shell/app_shell.dart';
import 'package:landgen_3d/screens/dashboard/dashboard_screen.dart';
import 'package:landgen_3d/screens/explore/explore_screen.dart';
import 'package:landgen_3d/screens/land_input/land_input_screen.dart';
import 'package:landgen_3d/screens/map_selection/map_selection_screen.dart';
import 'package:landgen_3d/screens/projects/projects_screen.dart';
import 'package:landgen_3d/screens/settings/settings_screen.dart';

class _ProjectTestClient extends http.BaseClient {
  int postCount = 0;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    if (request.method == 'POST') postCount++;
    return http.StreamedResponse(
      Stream<List<int>>.fromIterable([
        <int>[...'{\"projects\":[]}'.codeUnits],
      ]),
      200,
    );
  }
}

class _ProjectPreviewClient extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final boundary = [
      [0, 0],
      [20, 0],
      [20, 12],
      [0, 12],
      [0, 0],
    ];
    final Object body;
    if (request.url.path == '/api/v1/projects') {
      body = {
        'projects': [
          {
            'id': 'project-preview',
            'name': 'North Ridge',
            'status': 'active',
            'location': 'North district',
            'selected_layout_id': 'layout-preview',
            'updated_at': '2026-12-30T00:00:00Z',
          },
        ],
      };
    } else if (request.url.path.endsWith('/layouts/layout-preview')) {
      body = {
        'area': 240,
        'perimeter': 64,
        'local_coordinates': boundary,
        'land_id': 'land-preview',
        'name': 'North Ridge',
        'model_download_url': '/api/v1/lands/land-preview/model',
        'classification': {'shape': 'rectangular'},
        'layout': {
          'total_plots': 1,
          'plots': [
            {
              'plot_id': 'PLOT_001',
              'boundary': [
                [1, 1],
                [10, 1],
                [10, 8],
                [1, 8],
                [1, 1],
              ],
            },
          ],
        },
        'project_id': 'project-preview',
        'layout_id': 'layout-preview',
        'layout_version': 1,
      };
    } else {
      body = {
        'project': {
          'id': 'project-preview',
          'name': 'North Ridge',
          'status': 'active',
          'selected_layout_id': 'layout-preview',
        },
        'boundary': boundary,
        'latest_layout': {'id': 'layout-preview'},
      };
    }
    return http.StreamedResponse(
      Stream<List<int>>.value(utf8.encode(jsonEncode(body))),
      200,
      headers: const {'content-type': 'application/json'},
    );
  }
}

class _HealthyBackendClient extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async =>
      http.StreamedResponse(
        Stream<List<int>>.value(utf8.encode('{"status":"healthy"}')),
        200,
        headers: const {'content-type': 'application/json'},
      );
}

class _TestAppearanceController extends AppearanceController {
  VinyasaAppearanceMode _testMode = VinyasaAppearanceMode.dark;

  @override
  VinyasaAppearanceMode get mode => _testMode;

  @override
  ThemeMode get themeMode => switch (_testMode) {
    VinyasaAppearanceMode.dark => ThemeMode.dark,
    VinyasaAppearanceMode.light => ThemeMode.light,
    VinyasaAppearanceMode.system => ThemeMode.system,
  };

  @override
  Future<void> setMode(VinyasaAppearanceMode mode) async {
    _testMode = mode;
    notifyListeners();
  }
}

class _MemoryCredentialStore implements AuthCredentialStore {
  @override
  Future<String?> read() async => null;

  @override
  Future<void> write(String value) async {}

  @override
  Future<void> delete() async {}
}

void main() {
  testWidgets('project creation shows the five design stages and input modes', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(900, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.darkTheme, home: const CreateProjectScreen()),
    );

    expect(find.text('Enter a project name'), findsOneWidget);
    expect(find.text('Define'), findsOneWidget);
    expect(find.text('Locate'), findsOneWidget);
    expect(find.text('Analyze'), findsOneWidget);
    expect(find.text('Optimize'), findsOneWidget);
    expect(find.text('Visualize'), findsOneWidget);
    expect(find.text('Enter coordinates'), findsOneWidget);
    expect(find.text('Upload a survey'), findsOneWidget);
  });

  testWidgets('project name carries into the selected coordinate workflow', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.darkTheme, home: const CreateProjectScreen()),
    );
    await tester.enterText(find.byType(TextField).first, 'North Ridge');
    await tester.tap(find.text('Enter coordinates'));
    await tester.scrollUntilVisible(
      find.text('Continue'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('Continue'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));

    expect(find.byType(LandInputScreen), findsOneWidget);
    expect(
      tester
          .widget<TextFormField>(find.byType(TextFormField).first)
          .controller
          ?.text,
      'North Ridge',
    );
  });

  testWidgets('dashboard presents project metrics and first-project guidance', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(900, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final service = LandApiService(
      client: _ProjectTestClient(),
      baseUri: Uri.parse('http://localhost:8000'),
      requireAuthenticatedMutations: false,
    );
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: DashboardScreen(apiService: service),
      ),
    );
    await tester.pumpAndSettle();
    for (final width in [360.0, 390.0, 412.0]) {
      tester.view.physicalSize = Size(width, 900);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    }
    await tester.scrollUntilVisible(
      find.text('Illustrative project preview'),
      260,
      scrollable: find.byType(Scrollable).first,
    );

    expect(
      find.text('Design the land.\nSee the possibilities.'),
      findsOneWidget,
    );
    expect(find.text('Illustrative project preview'), findsOneWidget);
    expect(find.text('Map'), findsOneWidget);
    expect(find.text('Coordinate'), findsOneWidget);
    expect(find.text('Survey'), findsOneWidget);
  });

  testWidgets(
    'recent project preview uses saved project geometry and metadata',
    (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1200, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final service = LandApiService(
        client: _ProjectPreviewClient(),
        baseUri: Uri.parse('http://localhost:8000'),
        requireAuthenticatedMutations: false,
      );

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.darkTheme,
          home: DashboardScreen(apiService: service),
        ),
      );
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.text('Recent projects'),
        280,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('dashboard-project-preview')),
        240,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pumpAndSettle();

      expect(find.text('North Ridge'), findsOneWidget);
      expect(find.textContaining('North district'), findsOneWidget);
      expect(find.text('240 m²'), findsOneWidget);
      expect(find.text('1 plot'), findsOneWidget);
      expect(
        find.byKey(const ValueKey('dashboard-project-preview')),
        findsOneWidget,
      );
    },
  );

  testWidgets('bottom navigation opens actionable Explore workspace', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(360, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final appearance = AppearanceController();
    final service = LandApiService(
      client: _ProjectTestClient(),
      baseUri: Uri.parse('http://localhost:8000'),
      requireAuthenticatedMutations: false,
    );
    await tester.pumpWidget(
      AppearanceScope(
        controller: appearance,
        child: MaterialApp(
          theme: AppTheme.darkTheme,
          darkTheme: AppTheme.darkTheme,
          home: AppShell(apiService: service),
        ),
      ),
    );
    await tester.pumpAndSettle();
    for (final width in [360.0, 390.0, 412.0]) {
      tester.view.physicalSize = Size(width, 900);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(tester.widget<Text>(find.text('Projects').last).maxLines, 1);
      expect(tester.widget<Text>(find.text('Settings').last).maxLines, 1);
    }
    await tester.tap(find.byIcon(Icons.explore_outlined));
    await tester.pumpAndSettle();
    expect(find.text('Explore the studio'), findsOneWidget);
    expect(find.text('Automatic planning'), findsOneWidget);
    expect(find.text('Layout comparison'), findsOneWidget);
    expect(find.text('Advanced 3D Studio'), findsOneWidget);
    expect(find.text('UNSUPPORTED'), findsNothing);
    await tester.tap(find.text('Start a project'));
    await tester.pumpAndSettle();
    expect(
      find.byKey(const ValueKey('vinyasa-create-project')),
      findsOneWidget,
    );
    appearance.dispose();
  });

  testWidgets('saved-project create button opens the full workflow', (
    WidgetTester tester,
  ) async {
    final client = _ProjectTestClient();
    final service = LandApiService(
      client: client,
      baseUri: Uri.parse('http://localhost:8000'),
      requireAuthenticatedMutations: false,
    );
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: ProjectsScreen(apiService: service, showDesktopShell: false),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const ValueKey('projects-create-project')));
    await tester.pumpAndSettle();

    expect(
      find.byKey(const ValueKey('vinyasa-create-project')),
      findsOneWidget,
    );
    expect(find.text('SELECT INPUT METHOD'), findsOneWidget);
    expect(client.postCount, 0);
  });

  testWidgets('settings switch appearance modes and show live backend status', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.light;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    final appearance = _TestAppearanceController();
    final service = LandApiService(
      client: _HealthyBackendClient(),
      baseUri: Uri.parse('https://api.example.test'),
      requireAuthenticatedMutations: false,
    );

    Widget app() => AnimatedBuilder(
      animation: appearance,
      builder: (context, _) => AppearanceScope(
        controller: appearance,
        child: MaterialApp(
          theme: AppTheme.lightTheme,
          darkTheme: AppTheme.darkTheme,
          themeMode: appearance.themeMode,
          home: SettingsScreen(showDesktopShell: false, apiService: service),
        ),
      ),
    );

    await tester.pumpWidget(app());
    await tester.pumpAndSettle();
    expect(find.text('Connected'), findsOneWidget);
    expect(find.text('VINYASA v1.0.0'), findsOneWidget);
    expect(
      Theme.of(tester.element(find.byType(SettingsScreen))).brightness,
      Brightness.dark,
    );

    await tester.tap(find.text('Light'));
    await tester.pumpAndSettle();
    expect(
      Theme.of(tester.element(find.byType(SettingsScreen))).brightness,
      Brightness.light,
    );
    await tester.tap(find.text('System'));
    await tester.pumpAndSettle();
    expect(
      Theme.of(tester.element(find.byType(SettingsScreen))).brightness,
      Brightness.light,
    );
    appearance.dispose();
  });

  testWidgets('main pages stay within mobile and desktop widths', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final appearance = _TestAppearanceController();
    final service = LandApiService(
      client: _ProjectTestClient(),
      baseUri: Uri.parse('http://localhost:8000'),
      requireAuthenticatedMutations: false,
    );

    for (final width in [360.0, 390.0, 412.0, 1200.0]) {
      tester.view.physicalSize = Size(width, 900);
      for (final screen in <Widget>[
        const CreateProjectScreen(),
        ProjectsScreen(apiService: service, showDesktopShell: false),
        ExploreScreen(apiService: service),
        SettingsScreen(showDesktopShell: false, apiService: service),
      ]) {
        await tester.pumpWidget(
          AppearanceScope(
            controller: appearance,
            child: MaterialApp(
              theme: AppTheme.lightTheme,
              darkTheme: AppTheme.darkTheme,
              home: screen,
            ),
          ),
        );
        await tester.pumpAndSettle();
        final exception = tester.takeException();
        expect(exception, isNull, reason: '$width px: $screen');
      }
    }
    appearance.dispose();
  });

  testWidgets('desktop project navigation renders only one application shell', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final service = LandApiService(
      client: _ProjectTestClient(),
      baseUri: Uri.parse('http://localhost:8000'),
      requireAuthenticatedMutations: false,
    );
    final appearance = AppearanceController();
    await tester.pumpWidget(
      AppearanceScope(
        controller: appearance,
        child: MaterialApp(
          theme: AppTheme.darkTheme,
          home: AppShell(apiService: service),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Projects').first);
    await tester.pumpAndSettle();

    expect(find.text('Your projects'), findsOneWidget);
    expect(find.text('VINYASA'), findsOneWidget);
    expect(find.text('Back'), findsNothing);
    await tester.tap(find.text('Settings').first);
    await tester.pumpAndSettle();
    expect(find.text('Settings'), findsNWidgets(2));
    expect(find.text('VINYASA'), findsOneWidget);
    expect(find.text('LAND STUDIO'), findsOneWidget);
    expect(find.text('Back'), findsNothing);
    appearance.dispose();
  });

  testWidgets('VINYASA app uses dark theme and app name', (
    WidgetTester tester,
  ) async {
    final controller = AuthStartupController(
      AuthSessionService(credentialStore: _MemoryCredentialStore()),
    );
    await tester.pumpWidget(LandGenApp(authController: controller));
    expect(AppConstants.appName, 'VINYASA');
    expect(AppTheme.darkTheme.brightness, Brightness.dark);
    expect(AppTheme.lightTheme.brightness, Brightness.light);
    expect(VinyasaColors.obsidian, const Color(0xFF0F1318));
    expect(VinyasaColors.blackTitanium, const Color(0xFF191F26));
    expect(VinyasaColors.smokedGlass, const Color(0xFF303A44));
    expect(VinyasaColors.brushedSteel, const Color(0xFF67899F));
    expect(VinyasaColors.liquidSilver, const Color(0xFFA3AFBA));
    expect(VinyasaColors.platinum, const Color(0xFFE3E7EB));
    expect(VinyasaColors.porcelain, const Color(0xFFF5F5F3));
    expect(VinyasaColors.titaniumBlue, const Color(0xFF67899F));
    expect(VinyasaColors.glacialSteel, const Color(0xFFA3AFBA));
    expect(AppTheme.darkTheme.colorScheme.primary, VinyasaColors.titaniumBlue);
    expect(AppTheme.lightTheme.colorScheme.primary, VinyasaColors.titaniumBlue);
    expect(find.byType(SplashScreen), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
    controller.dispose();
  });

  testWidgets('splash video failure uses WebP and navigates once', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: SplashScreen(
          videoInitializer: (_) async => throw Exception('video unavailable'),
          dashboardBuilder: (_) =>
              const Scaffold(body: Text('VINYASA dashboard')),
        ),
      ),
    );
    await tester.pump();
    expect(find.byType(Image), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(find.text('VINYASA dashboard'), findsOneWidget);
  });

  testWidgets('splash navigation waits until the app resumes', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: SplashScreen(
          videoInitializer: (_) async => throw Exception('video unavailable'),
          dashboardBuilder: (_) =>
              const Scaffold(body: Text('VINYASA dashboard')),
        ),
      ),
    );
    await tester.pump();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    expect(find.byType(SplashScreen), findsOneWidget);

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(find.text('VINYASA dashboard'), findsOneWidget);
  });

  testWidgets('splash skips motion when system animation is disabled', (
    WidgetTester tester,
  ) async {
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    var videoInitializations = 0;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: MediaQuery(
          data: const MediaQueryData(disableAnimations: true),
          child: SplashScreen(
            videoInitializer: (_) async {
              videoInitializations++;
              throw Exception('should not initialize video');
            },
            dashboardBuilder: (_) =>
                const Scaffold(body: Text('VINYASA dashboard')),
          ),
        ),
      ),
    );
    await tester.pump();
    expect(videoInitializations, 0);
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(find.text('VINYASA dashboard'), findsOneWidget);
  });

  testWidgets('theme palette follows the active light theme', (
    WidgetTester tester,
  ) async {
    late VinyasaPalette palette;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.lightTheme,
        home: Builder(
          builder: (context) {
            palette = context.vinyasaPalette;
            return const Scaffold(body: Text('Porcelain theme'));
          },
        ),
      ),
    );

    expect(palette.background, VinyasaColors.porcelain);
    expect(palette.foreground, VinyasaColors.lightText);
  });

  testWidgets('round 2 map starts in satellite mode', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1228, 768);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.darkTheme, home: const MapSelectionScreen()),
    );
    expect(find.text('Select your land'), findsOneWidget);
    expect(find.text('Satellite'), findsOneWidget);
  });

  testWidgets('manual coordinate entry exposes a live desktop blueprint', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1228, 768);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: const LandInputScreen(initialProjectName: 'Test Parcel'),
      ),
    );
    for (var i = 0; i < 3; i++) {
      await tester.enterText(
        find.byKey(ValueKey('longitude-$i')),
        '77.${5945 + i}',
      );
      await tester.enterText(
        find.byKey(ValueKey('latitude-$i')),
        '12.${9715 + i}',
      );
    }
    await tester.pump();
    expect(find.text('Define site with coordinates'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('coordinate-blueprint-preview')),
      findsOneWidget,
    );
  });

  testWidgets('CSV upload uses readable light-theme text and controls', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.lightTheme, home: const CsvUploadScreen()),
    );

    final title = tester.widget<Text>(find.text('Import survey CSV'));
    final browseButton = tester.widget<ElevatedButton>(
      find.widgetWithText(ElevatedButton, 'Choose CSV'),
    );

    expect(title.style?.color, VinyasaPalette.light.foreground);
    expect(
      browseButton.style?.backgroundColor?.resolve({}),
      AppTheme.lightTheme.colorScheme.primary,
    );
    expect(
      browseButton.style?.foregroundColor?.resolve({}),
      AppTheme.lightTheme.colorScheme.onPrimary,
    );
  });

  testWidgets('error component retries through its supplied callback', (
    WidgetTester tester,
  ) async {
    var retries = 0;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.darkTheme,
        home: Scaffold(
          body: VinyasaErrorState(
            title: 'Unable to load',
            message: 'Check the connection and retry.',
            onRetry: () => retries++,
          ),
        ),
      ),
    );

    await tester.tap(find.text('Try again'));
    expect(retries, 1);
  });
}
