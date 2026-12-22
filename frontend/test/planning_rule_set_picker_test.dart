import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';
import 'package:landgen_3d/widgets/planning_rule_set_picker.dart';

void main() {
  testWidgets('loads rule options and selected details from backend', (
    tester,
  ) async {
    var selectedRuleSet = 'structural';
    final service = LandApiService(
      client: MockClient((request) async {
        if (request.url.path == '/api/v1/planning/rule-sets') {
          return http.Response(
            jsonEncode({
              'rule_sets': ['structural', 'custom_site'],
            }),
            200,
          );
        }
        final ruleSet = request.url.pathSegments.last;
        return http.Response(
          jsonEncode({
            'rule_set': ruleSet,
            'label': ruleSet == 'structural'
                ? 'Structural checks'
                : 'Custom site rules',
            'status': 'unverified',
            'note': 'Authority confirmation required.',
          }),
          200,
        );
      }),
      baseUri: Uri.parse('http://127.0.0.1:8000'),
    );

    await tester.pumpWidget(
      MaterialApp(
        home: StatefulBuilder(
          builder: (context, setState) => Scaffold(
            body: PlanningRuleSetPicker(
              value: selectedRuleSet,
              service: service,
              onChanged: (value) => setState(() => selectedRuleSet = value),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Structural checks only'), findsOneWidget);
    expect(find.textContaining('Status: unverified'), findsOneWidget);

    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    expect(find.text('custom site'), findsOneWidget);
    await tester.tap(find.text('custom site'));
    await tester.pumpAndSettle();
    expect(selectedRuleSet, 'custom_site');
    expect(find.textContaining('Custom site rules'), findsOneWidget);
  });

  testWidgets('shows an actionable error when rule sets cannot be loaded', (
    tester,
  ) async {
    final service = LandApiService(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({'detail': 'Planning service unavailable.'}),
          503,
        ),
      ),
      baseUri: Uri.parse('http://127.0.0.1:8000'),
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: PlanningRuleSetPicker(
            value: 'structural',
            service: service,
            onChanged: (_) {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.textContaining('Could not load planning rule sets'),
      findsOneWidget,
    );
    expect(find.text('Retry rule-set lookup'), findsOneWidget);
  });
}
