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
import 'package:landgen_3d/screens/land_input/land_input_screen.dart';

class _ProjectTestClient extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    return http.StreamedResponse(
      Stream<List<int>>.fromIterable([
        <int>[...'{\"projects\":[]}'.codeUnits],
      ]),
      200,
    );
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
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.darkTheme, home: const CreateProjectScreen()),
    );

    expect(find.text('Define'), findsOneWidget);
    expect(find.text('Locate'), findsOneWidget);
    expect(find.text('Analyze'), findsOneWidget);
    expect(find.text('Optimize'), findsOneWidget);
    expect(find.text('Visualize'), findsOneWidget);
    expect(find.text('Select on map'), findsOneWidget);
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
      find.text('Continue to site definition'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('Continue to site definition'));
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
    await tester.scrollUntilVisible(
      find.text('Your workspace is ready'),
      260,
      scrollable: find.byType(Scrollable).first,
    );

    expect(find.text('Shape the land.\nDefine the future.'), findsOneWidget);
    expect(find.text('Workspace overview'), findsOneWidget);
    expect(find.text('Your workspace is ready'), findsOneWidget);
    expect(find.text('Map'), findsOneWidget);
    expect(find.text('Coordinate'), findsOneWidget);
    expect(find.text('Survey'), findsOneWidget);
  });

  testWidgets('bottom navigation opens Explore placeholder', (
    WidgetTester tester,
  ) async {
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
    await tester.tap(find.text('Explore'));
    await tester.pumpAndSettle();
    expect(find.text('Studio preview unavailable'), findsOneWidget);
    expect(find.text('UNSUPPORTED'), findsOneWidget);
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
    expect(VinyasaColors.obsidian, const Color(0xFF0E1214));
    expect(VinyasaColors.blackTitanium, const Color(0xFF191D20));
    expect(VinyasaColors.smokedGlass, const Color(0xFF262C30));
    expect(VinyasaColors.brushedSteel, const Color(0xFF596269));
    expect(VinyasaColors.liquidSilver, const Color(0xFFB9C0C5));
    expect(VinyasaColors.platinum, const Color(0xFFE5E8EA));
    expect(VinyasaColors.porcelain, const Color(0xFFF5F5F3));
    expect(VinyasaColors.titaniumBlue, const Color(0xFF4F8FEA));
    expect(VinyasaColors.glacialSteel, const Color(0xFF74A9F2));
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

  testWidgets('CSV upload uses readable light-theme text and controls', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.lightTheme, home: const CsvUploadScreen()),
    );

    final title = tester.widget<Text>(find.text('Upload Survey Data'));
    final browseButton = tester.widget<ElevatedButton>(
      find.widgetWithText(ElevatedButton, 'Browse Files'),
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
