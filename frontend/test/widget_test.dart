import 'package:flutter_test/flutter_test.dart';
import 'package:landgen_3d/main.dart';

void main() {
  testWidgets('LandGen 3D splash screen navigates to dashboard', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const LandGenApp());
    await tester.pumpAndSettle();

    expect(find.text('Designed with intelligence.'), findsOneWidget);
  });
}
