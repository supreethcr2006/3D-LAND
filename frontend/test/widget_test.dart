import 'package:flutter_test/flutter_test.dart';
import 'package:landgen_3d/main.dart';

void main() {
  testWidgets('LandGen 3D splash screen navigates to dashboard', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const LandGenApp());

    // Verify splash screen.
    expect(find.text('LANDGEN 3D'), findsOneWidget);

    // Wait for the splash screen timer.
    await tester.pump(const Duration(seconds: 3));

    // Allow the dashboard navigation animation to finish.
    await tester.pump(const Duration(milliseconds: 500));

    // Verify dashboard.
    expect(find.text('Welcome to LandGen 3D'), findsOneWidget);
  });
}
