import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';

const _backendUrl = String.fromEnvironment('LAND_API_INTEGRATION_URL');

void main() {
  test(
    'Flutter API service completes the live backend workflow',
    () async {
      final service = LandApiService(baseUri: Uri.parse(_backendUrl));
      const coordinates = [
        [0.0, 0.0],
        [60 / 111319.49, 0.0],
        [60 / 111319.49, 40 / 110574],
        [0.0, 40 / 110574],
        [0.0, 0.0],
      ];
      const requirements = LandPlanningRequirements(
        plotWidth: 5,
        plotLength: 6,
        roadWidth: 4,
        setbackDistance: 1,
        openSpacePercentage: 10,
        buildingHeight: 2,
      );

      final created = await service.createLand(
        coordinates: coordinates,
        name: 'Flutter integration test',
        requirements: requirements,
      );
      expect(created.layout, isNotNull);
      expect(created.plots, isNotEmpty);
      expect(created.classification['classifications'], isA<List>());

      final classification = await service.classifyLand(
        coordinates: coordinates,
      );
      expect(classification['features'], isA<Map>());

      final ruleSets = await service.getPlanningRuleSets();
      expect(ruleSets, contains('structural'));
      expect(
        (await service.getPlanningRuleSet('structural'))['rule_set'],
        'structural',
      );

      final validation = await service.validateLayout(
        landBoundary: created.boundary,
        layout: created.layout!,
      );
      expect(validation['is_valid'], isTrue);

      final automatic = await service.recommendLayout(
        coordinates: coordinates,
        name: created.name,
        requirements: requirements.copyWith(preferredOrientation: 'auto'),
        landId: 'flutter-auto-preview',
      );
      expect(automatic['layout'], isA<Map>());

      final normal = await service.recommendLayout(
        coordinates: coordinates,
        name: created.name,
        requirements: requirements.copyWith(preferredOrientation: 'normal'),
        landId: 'flutter-normal-preview',
      );
      final rotated = await service.recommendLayout(
        coordinates: coordinates,
        name: created.name,
        requirements: requirements.copyWith(preferredOrientation: 'rotated'),
        landId: 'flutter-rotated-preview',
      );
      final normalLayout = Map<String, dynamic>.from(normal['layout'] as Map)
        ..['layout_id'] = 'normal';
      final rotatedLayout = Map<String, dynamic>.from(rotated['layout'] as Map)
        ..['layout_id'] = 'rotated';
      final comparison = await service.compareLayouts(
        landBoundary: created.boundary,
        layouts: [normalLayout, rotatedLayout],
      );
      expect(comparison['is_valid_comparison'], isTrue);
      expect(comparison['recommended_layout_id'], isA<String>());

      final csv = StringBuffer('longitude,latitude\n');
      for (final point in coordinates) {
        csv.writeln('${point[0]},${point[1]}');
      }
      final uploaded = await service.createLandFromCsv(
        filename: 'boundary.csv',
        bytes: Uint8List.fromList(utf8.encode(csv.toString())),
        name: 'Flutter CSV integration test',
        requirements: requirements,
      );
      expect(uploaded.plots, isNotEmpty);

      final modelBytes = await service.downloadModel(created.modelDownloadUrl);
      expect(modelBytes, hasLength(greaterThan(12)));
      expect(modelBytes.take(4).toList(), [0x67, 0x6c, 0x54, 0x46]);
    },
    skip: _backendUrl.isEmpty
        ? 'Set LAND_API_INTEGRATION_URL to run against a live backend.'
        : null,
    timeout: const Timeout(Duration(minutes: 3)),
  );
}
